// Runs one piece of an agent's code, then exits. First line of stdin: the code, as a JSON string. Then one JSON line per message, both ways.
// With an argument, it reads the description of an API instead: a JSON list, its text and its address.
// Before the agent's code starts, the process loses every right but reading, writing and memory.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <quickjs/quickjs.h>
#include "prelude.h"
#include "strip.h"
#include "describe.h"

#define LINE_MAX_BYTES (32u << 20)
static char *pend; static size_t held, room;
static int over;

static void quit(const char *why) { dprintf(1, "{\"t\":\"fail\",\"error\":\"%s\",\"logs\":[],\"emitted\":[]}\n", why); _exit(1); }
static void put(const char *s, size_t n) { while (n) { ssize_t k = write(1, s, n); if (k < 0 && errno == EINTR) continue; if (k <= 0) _exit(1); s += k; n -= k; } }

// The next line, NUL-terminated, to be freed; NULL at the end.
static char *line(void) {
  size_t seen = 0;
  for (;;) {
    char *nl = held > seen ? memchr(pend + seen, '\n', held - seen) : NULL;
    if (nl) { size_t n = nl - pend; char *out = malloc(n + 1); if (!out) quit("out of memory"); memcpy(out, pend, n); out[n] = 0; held -= n + 1; memmove(pend, nl + 1, held); return out; }
    seen = held;
    if (held == room) { if (room >= LINE_MAX_BYTES) quit("a message is too long"); room = room ? room * 2 : 65536; pend = realloc(pend, room); if (!pend) quit("out of memory"); }
    ssize_t k = read(0, pend + held, room - held);
    if (k < 0 && errno == EINTR) continue;
    if (k <= 0) return NULL;
    held += k;
  }
}

// What is said before the next wait leaves in one piece, so that the server sees together what was asked together.
static char *said; static size_t said_n, said_room;
static void keep(const char *s, size_t n) {
  if (said_n + n > said_room) { said_room = (said_n + n) * 2; said = realloc(said, said_room); if (!said) quit("out of memory"); }
  memcpy(said + said_n, s, n); said_n += n;
}
static void tell(void) { put(said, said_n); said_n = 0; }

static JSValue js_send(JSContext *c, JSValueConst self, int n, JSValueConst *a) {
  size_t len; const char *s = JS_ToCStringLen(c, &len, a[0]); if (!s) return JS_EXCEPTION;
  if (len > 6 && !memcmp(s, "{\"t\":\"", 6) && s[6] != 'c') over = 1;
  keep(s, len); keep("\n", 1); JS_FreeCString(c, s); return JS_UNDEFINED;
}

static int tired(JSRuntime *r, void *o) { struct timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return t.tv_sec >= 20; }

static void load(JSContext *c, const uint8_t *b, size_t n) {
  JSValue f = JS_ReadObject(c, b, n, JS_READ_OBJ_BYTECODE); if (JS_IsException(f)) quit("the runner is broken");
  JSValue v = JS_EvalFunction(c, f); if (JS_IsException(v)) quit("the runner does not start"); JS_FreeValue(c, v);
}

// Nothing that the server had open stays within reach. Before Linux 5.9 there is no close_range, and some containers refuse it.
static void alone(void) {
  if (!close_range(3, ~0u, 0)) return;
  DIR *d = opendir("/proc/self/fd"); if (!d) quit("the sandbox does not close");
  for (struct dirent *e; (e = readdir(d));) { int n = atoi(e->d_name); if (n > 2 && n != dirfd(d)) close(n); }
  closedir(d);
}

// When memory is short, the system ends this process and not the server.
static void expendable(void) { int f = open("/proc/self/oom_score_adj", O_WRONLY | O_CLOEXEC); if (f >= 0) { if (write(f, "1000", 4) < 0) {} close(f); } }

static void jail(size_t room) {
  struct rlimit m = { room, room }, none = { 0, 0 }, cpu = { 30, 30 };
  if (setrlimit(RLIMIT_AS, &m) || setrlimit(RLIMIT_CORE, &none) || setrlimit(RLIMIT_CPU, &cpu)) quit("the sandbox does not close");
#if defined(__x86_64__)
  const unsigned arch = AUDIT_ARCH_X86_64;
#elif defined(__aarch64__)
  const unsigned arch = AUDIT_ARCH_AARCH64;
#endif
#define OK(n) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, n, 0, 1), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)
  struct sock_filter f[] = {
    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, arch, 1, 0), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
    OK(__NR_read), OK(__NR_write), OK(__NR_brk), OK(__NR_munmap), OK(__NR_mremap), OK(__NR_madvise), OK(__NR_clock_gettime),
    OK(__NR_gettimeofday), OK(__NR_futex), OK(__NR_exit), OK(__NR_exit_group), OK(__NR_rt_sigreturn),
    // Memory, but never to run as code.
    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_mmap, 0, 3), BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[2])),
    BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, PROT_EXEC, 1, 0), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
  };
  struct sock_fprog p = { sizeof f / sizeof *f, f };
  if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) quit("the sandbox does not close");
}

int main(int n_args, char **args) {
  int describes = n_args > 1;
  alone(); expendable();
  JSRuntime *r = JS_NewRuntime(); JS_SetMemoryLimit(r, describes ? 768u << 20 : 128u << 20); JS_SetMaxStackSize(r, 1u << 20); JS_SetInterruptHandler(r, tired, NULL);
  JSContext *c = JS_NewContext(r); JSValue g = JS_GetGlobalObject(c);
  JS_SetPropertyStr(c, g, "__send", JS_NewCFunction(c, js_send, "send", 1));
  if (describes) load(c, describe, describe_size); else load(c, prelude, prelude_size);
  tzset();
  jail(describes ? 1024u << 20 : 512u << 20);
  char *first = line(); if (!first) return 1;
  JSValue code = JS_ParseJSON(c, first, strlen(first), "code"); free(first);
  if (describes) {
    JSValue f = JS_GetPropertyStr(c, g, "__describe"), a[2] = { JS_GetPropertyUint32(c, code, 0), JS_GetPropertyUint32(c, code, 1) }, v = JS_Call(c, f, JS_UNDEFINED, 2, a);
    int bad = JS_IsException(v); if (bad && tired(r, NULL)) quit("the description takes more than 20 s to read: give the address of its JSON form, if it has one"); if (bad) { JSValue o = JS_NewObject(c); JS_SetPropertyStr(c, o, "t", JS_NewString(c, "fail")); JSValue e = JS_GetException(c); JS_SetPropertyStr(c, o, "error", JS_GetPropertyStr(c, e, "message")); v = JS_JSONStringify(c, o, JS_UNDEFINED, JS_UNDEFINED); }
    size_t len; const char *s = JS_ToCStringLen(c, &len, v); if (!s) quit("the description is too big"); put(s, len); put("\n", 1); _exit(0);
  }
  const char *src = JS_ToCString(c, code); if (!src) quit("no code");
  JSValue f;
  for (int turn = 0; ; turn++) {
    size_t n = strlen(src) + 40; char *whole = malloc(n); if (!whole) quit("out of memory");
    int k = snprintf(whole, n, "(async () => {%s\n})()", src);
    f = JS_Eval(c, whole, k, "code.ts", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY); free(whole);
    if (!JS_IsException(f) || turn) break;
    // Not JavaScript: TypeScript perhaps. What removes its types is loaded only now.
    JS_FreeValue(c, JS_GetException(c)); load(c, strip, strip_size);
    // `return` stands outside a function for it too, so it gets the same wrapping.
    char *w = malloc(n); int j = snprintf(w, n, "(async () => {%s\n})()", src);
    JSValue s = JS_GetPropertyStr(c, g, "__strip"), a = JS_NewStringLen(c, w, j), out = JS_Call(c, s, JS_UNDEFINED, 1, &a); free(w);
    if (JS_IsException(out)) { f = out; break; }
    size_t len; const char *t = JS_ToCStringLen(c, &len, out);
    f = JS_Eval(c, t, len, "code.ts", JS_EVAL_TYPE_GLOBAL | JS_EVAL_FLAG_COMPILE_ONLY); break;
  }
  JSValue p = JS_IsException(f) ? f : JS_EvalFunction(c, f);
  if (JS_IsException(p)) {  // Said the way a failing promise says it.
    JSValue e = JS_GetException(c), ctor = JS_GetPropertyStr(c, g, "Promise"), rej = JS_GetPropertyStr(c, ctor, "reject"); p = JS_Call(c, rej, ctor, 1, &e);
  }
  JSValue follow = JS_GetPropertyStr(c, g, "__follow"), done = JS_Call(c, follow, JS_UNDEFINED, 1, &p); JS_FreeValue(c, done);
  for (;;) {
    JSContext *x; int k; while ((k = JS_ExecutePendingJob(r, &x)) > 0) if (over) break;
    if (over) { tell(); _exit(0); }
    if (k < 0) { JSValue e = JS_GetException(x); JS_FreeValue(x, e); if (tired(r, NULL)) quit("too much computing: 20 s at most"); }
    if (tired(r, NULL)) quit("too much computing: 20 s at most");
    tell();
    char *m = line(); if (!m) _exit(1);
    JSValue reply = JS_GetPropertyStr(c, g, "__reply"), a = JS_NewString(c, m); free(m);
    JSValue v = JS_Call(c, reply, JS_UNDEFINED, 1, &a); if (JS_IsException(v)) quit("an answer could not be read");
    JS_FreeValue(c, a); JS_FreeValue(c, reply);
  }
}

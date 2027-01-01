// Carries the server's questions to the sources. Started by wait.c at the first question, with the listening socket as descriptor 3.
// It keeps its connections open, and leaves after 90 s of rest.
// A question:  "ID METHOD URL-LENGTH HEADERS-LENGTH BODY-LENGTH\n" then the three texts; one header a line.
// METHOD "RUN" asks a local MCP server instead: URL names it, each header is "arg TEXT" or "env NAME=TEXT", and the body is one JSON-RPC message
// whose id is ID. The program starts at its first question and stays as long as this one.
// METHOD may begin with "?": the answer must come soon; or with "!": soon too, and from a public address only, for the addresses that a source gives.
// An answer:   "ID STATUS SESSION-LENGTH BODY-LENGTH\n" then the two texts; status 0 when there is none, and the body says why.
#include <arpa/inet.h>
#include <curl/curl.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <signal.h>
#include <netinet/in.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define PEERS 32
#define MOST (16u << 20)
typedef struct { char *p; size_t n, room; } Buf;
typedef struct { int fd; unsigned gen; Buf in; } Peer;
typedef struct { int peer; unsigned gen; char id[24], session[256]; Buf body; struct curl_slist *heads; int inner; char *send, err[CURL_ERROR_SIZE]; } Trip;
#define LOCALS 16
typedef struct Wait { struct Wait *next; int peer; unsigned gen; char id[24]; time_t since; } Wait;
typedef struct { char *name; pid_t pid; int in, out, greeted; Buf rx, later, tx; Wait *waits; } Local;
static Local locals[LOCALS];
static Peer peers[PEERS]; static int trips; static unsigned gens;

static int add(Buf *b, const void *s, size_t n) {
  if (b->n + n > b->room) { size_t r = (b->n + n) * 2; char *p = realloc(b->p, r); if (!p) return 0; b->p = p; b->room = r; }
  memcpy(b->p + b->n, s, n); b->n += n; return 1;
}
static size_t on_body(char *s, size_t a, size_t n, void *o) { Trip *t = o; n *= a; if (t->body.n + n > MOST) return 0; return add(&t->body, s, n) ? n : 0; }
static size_t on_head(char *s, size_t a, size_t n, void *o) {
  Trip *t = o; n *= a; static const char k[] = "mcp-session-id:"; size_t m = sizeof k - 1;
  if (n > m && !strncasecmp(s, k, m)) { while (m < n && s[m] == ' ') m++; size_t e = n; while (e > m && (s[e-1] == '\r' || s[e-1] == '\n')) e--; if (e - m < sizeof t->session) { memcpy(t->session, s + m, e - m); t->session[e - m] = 0; } }
  // A source that wants a sign-in says where it is described: given in place of the session, which it then has not.
  static const char w[] = "www-authenticate:", r[] = "resource_metadata=\"";
  if (n > sizeof w - 1 && !strncasecmp(s, w, sizeof w - 1)) { char *at = memmem(s, n, r, sizeof r - 1), *e; if (at && (at += sizeof r - 1, e = memchr(at, '"', s + n - at)) && (size_t)(e - at) < sizeof t->session) { memcpy(t->session, at, e - at); t->session[e - at] = 0; } }
  return n;
}
static void leave(Peer *p) { close(p->fd); free(p->in.p); memset(p, 0, sizeof *p); p->fd = -1; }
static void put(Peer *p, const char *s, size_t n) {
  while (n) { ssize_t k = send(p->fd, s, n, MSG_NOSIGNAL); if (k < 0 && errno == EINTR) continue; if (k <= 0) { leave(p); return; } s += k; n -= k; }
}
static void back(Trip *t, long status) {
  Peer *p = &peers[t->peer]; if (p->fd < 0 || p->gen != t->gen) return;
  char h[96]; int n = snprintf(h, sizeof h, "%s %ld %zu %zu\n", t->id, status, strlen(t->session), t->body.n);
  Buf b = {0}; if (!add(&b, h, n) || !add(&b, t->session, strlen(t->session)) || (t->body.n && !add(&b, t->body.p, t->body.n))) { free(b.p); leave(p); return; }
  put(p, b.p, b.n); free(b.p);
}
static void tell(int peer, unsigned gen, const char *id, long status, const char *body, size_t n) {
  Trip t = { .peer = peer, .gen = gen, .body = { (char *)body, n, n } }; snprintf(t.id, sizeof t.id, "%s", id); back(&t, status);
}
static void drop(Trip *t) { curl_slist_free_all(t->heads); free(t->body.p); free(t->send); free(t); trips--; }

// The id of a JSON-RPC answer, among the keys of the outer object only; -1 when it is not one.
static long answer_id(const char *s, size_t n) {
  int depth = 0, method = 0; long id = -1;
  for (size_t i = 0; i < n; i++) {
    if (s[i] == '{' || s[i] == '[') depth++; else if (s[i] == '}' || s[i] == ']') depth--;
    else if (s[i] == '"') {
      size_t a = ++i; while (i < n && s[i] != '"') i += s[i] == '\\' ? 2 : 1; if (i >= n) return -1;
      size_t k = i + 1; while (k < n && (s[k] == ' ' || s[k] == '\t')) k++;
      if (depth != 1 || k >= n || s[k] != ':') continue;
      if (i - a == 6 && !memcmp(s + a, "method", 6)) method = 1;
      if (i - a == 2 && !memcmp(s + a, "id", 2)) { char d[24] = {0}; size_t m = 0; for (k++; k < n && m < 20; k++) { if (s[k] >= '0' && s[k] <= '9') d[m++] = s[k]; else if (m || s[k] != ' ') break; } if (m) id = atol(d); }
    }
  }
  return method ? -1 : id;
}
static void end(Local *l, const char *why) {
  for (Wait *w = l->waits, *x; w; w = x) { x = w->next; tell(w->peer, w->gen, w->id, 0, why, strlen(why)); free(w); }
  kill(-l->pid, SIGKILL); waitpid(l->pid, NULL, 0); close(l->in); close(l->out); free(l->name); free(l->rx.p); free(l->later.p); free(l->tx.p); memset(l, 0, sizeof *l);
}
static void feed(Local *l) {
  while (l->tx.n) { ssize_t k = write(l->in, l->tx.p, l->tx.n); if (k < 0 && errno == EINTR) continue; if (k <= 0) return; l->tx.n -= k; memmove(l->tx.p, l->tx.p + k, l->tx.n); }
}
static void hear(Local *l) {
  char b[65536]; ssize_t g = read(l->out, b, sizeof b); if (g < 0 && (errno == EINTR || errno == EAGAIN)) return;
  if (g <= 0 || l->rx.n > MOST || !add(&l->rx, b, g)) return end(l, "the local program stopped");
  char *nl; while (l->rx.n && (nl = memchr(l->rx.p, '\n', l->rx.n))) {
    size_t n = nl - l->rx.p; long id = answer_id(l->rx.p, n);
    if (!id && !l->greeted) { static const char go[] = "{\"jsonrpc\":\"2.0\",\"method\":\"notifications/initialized\"}\n"; l->greeted = 1; add(&l->tx, go, sizeof go - 1); if (l->later.n) add(&l->tx, l->later.p, l->later.n); l->later.n = 0; feed(l); }
    else if (id > 0) for (Wait **w = &l->waits; *w; w = &(*w)->next) if (atol((*w)->id) == id) { Wait *x = *w; tell(x->peer, x->gen, x->id, 200, l->rx.p, n); *w = x->next; free(x); break; }
    l->rx.n -= n + 1; memmove(l->rx.p, nl + 1, l->rx.n);
  }
}
static Local *start(const char *name, char *heads) {
  Local *l = NULL; for (int i = 0; i < LOCALS; i++) { if (locals[i].name && !strcmp(locals[i].name, name)) return &locals[i]; if (!locals[i].name && !l) l = &locals[i]; }
  int in[2], out[2]; if (!l || pipe2(in, O_CLOEXEC)) return NULL; if (pipe2(out, O_CLOEXEC)) { close(in[0]); close(in[1]); return NULL; }
  char *argv[64], *env[64]; int a = 0, e = 0; for (char *s, *h = strtok_r(heads, "\n", &s); h; h = strtok_r(NULL, "\n", &s)) { if (!strncmp(h, "arg ", 4) && a < 63) argv[a++] = h + 4; if (!strncmp(h, "env ", 4) && e < 63) env[e++] = h + 4; } argv[a] = env[e] = NULL;
  l->pid = a ? fork() : -1;
  if (!l->pid) { setsid(); prctl(PR_SET_PDEATHSIG, SIGKILL); dup2(in[0], 0); dup2(out[1], 1); int no = open("/dev/null", O_WRONLY); dup2(no, 2); close_range(3, ~0u, 0); execvpe(argv[0], argv, env); _exit(127); }
  close(in[0]); close(out[1]); l->in = in[1]; l->out = out[0]; if (l->pid < 0) { close(l->in); close(l->out); memset(l, 0, sizeof *l); return NULL; }
  fcntl(l->in, F_SETFL, O_NONBLOCK); fcntl(l->out, F_SETFL, O_NONBLOCK); l->name = strdup(name);
  static const char hi[] = "{\"jsonrpc\":\"2.0\",\"id\":0,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2025-06-18\",\"capabilities\":{},\"clientInfo\":{\"name\":\"magma\",\"version\":\"0.1\"}}}\n";
  add(&l->tx, hi, sizeof hi - 1); feed(l); return l;
}
static void run_local(int i, const char *id, const char *name, char *heads, const char *body, size_t n) {
  Local *l = start(name, heads); if (!l) { const char *w = "the local program does not start"; return tell(i, peers[i].gen, id, 0, w, strlen(w)); }
  Wait *w = calloc(1, sizeof *w); w->peer = i; w->gen = peers[i].gen; snprintf(w->id, sizeof w->id, "%s", id); w->since = time(NULL); w->next = l->waits; l->waits = w;
  Buf *b = l->greeted ? &l->tx : &l->later; add(b, body, n); add(b, "\n", 1); feed(l);
}

// An address of the internet: not of this machine, of a private network, of a link, or of several machines.
static int open4(uint32_t a) {
  static const struct { uint32_t net; int bits; } no[] = { {0, 8}, {0x0A000000, 8}, {0x64400000, 10}, {0x7F000000, 8}, {0xA9FE0000, 16}, {0xAC100000, 12}, {0xC0000000, 24}, {0xC0A80000, 16}, {0xC6120000, 15}, {0xE0000000, 3} };
  for (size_t i = 0; i < sizeof no / sizeof *no; i++) if ((a ^ no[i].net) >> (32 - no[i].bits) == 0) return 0;
  return 1;
}
static int is_open(const struct sockaddr *a) {
  if (a->sa_family == AF_INET) return open4(ntohl(((const struct sockaddr_in *)a)->sin_addr.s_addr));
  if (a->sa_family != AF_INET6) return 0;
  const unsigned char *b = ((const struct sockaddr_in6 *)a)->sin6_addr.s6_addr; uint32_t last; memcpy(&last, b + 12, 4);
  static const unsigned char nat64[12] = {0, 0x64, 0xFF, 0x9B}; if (!memcmp(b, nat64, 12)) return open4(ntohl(last));
  // 2002:: and 2001:0:: hold an IPv4 address of their own.
  return b[0] >> 5 == 1 && !(b[0] == 0x20 && b[1] == 2) && !(b[0] == 0x20 && b[1] == 1 && !b[2] && !b[3]);
}
static curl_socket_t outside(void *o, curlsocktype k, struct curl_sockaddr *a) {
  (void)k; if (!is_open(&a->addr)) { ((Trip *)o)->inner = 1; return CURL_SOCKET_BAD; }
  return socket(a->family, a->socktype | SOCK_CLOEXEC, a->protocol);
}

// Takes one whole question of a peer; 0 when there is none, -1 when it makes no sense.
static int take(CURLM *m, int i) {
  Peer *p = &peers[i]; char *nl = p->in.n ? memchr(p->in.p, '\n', p->in.n) : NULL; if (!nl) return p->in.n > 200 ? -1 : 0;
  char id[24], method[12]; size_t u, h, b, top = nl + 1 - p->in.p; *nl = 0;
  int ok = sscanf(p->in.p, "%23s %11s %zu %zu %zu", id, method, &u, &h, &b) == 5 && u < 65536 && h < 262144 && b <= MOST; *nl = '\n'; if (!ok) return -1;
  size_t all = top + u + h + b; if (p->in.n < all) return 0;
  Trip *t = calloc(1, sizeof *t); char *url = strndup(p->in.p + top, u), *heads = strndup(p->in.p + top + u, h); if (!t || !url || !heads || !(t->send = malloc(b + 1))) exit(1);
  memcpy(t->send, p->in.p + top + u + h, b); t->peer = i; t->gen = p->gen; strcpy(t->id, id);
  p->in.n -= all; memmove(p->in.p, p->in.p + all, p->in.n);
  if (!strcmp(method, "RUN")) { run_local(i, id, url, heads, t->send, b); free(url); free(heads); free(t->send); free(t); return 1; }
  char *verb = method; int soon = *verb == '?' || *verb == '!', far = *verb == '!'; verb += soon;
  for (char *s, *l = strtok_r(heads, "\n", &s); l; l = strtok_r(NULL, "\n", &s)) t->heads = curl_slist_append(t->heads, l);
  t->heads = curl_slist_append(t->heads, "Expect:");
  CURL *c = curl_easy_init(); curl_easy_setopt(c, CURLOPT_URL, url); curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, "http,https"); curl_easy_setopt(c, CURLOPT_HTTPHEADER, t->heads);
  curl_easy_setopt(c, CURLOPT_CUSTOMREQUEST, verb); if (b || !strcmp(verb, "POST")) { curl_easy_setopt(c, CURLOPT_POSTFIELDS, t->send); curl_easy_setopt(c, CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)b); }
  if (!strcmp(verb, "HEAD")) curl_easy_setopt(c, CURLOPT_NOBODY, 1L);   // otherwise it waits for a body that never comes
  curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, on_body); curl_easy_setopt(c, CURLOPT_WRITEDATA, t); curl_easy_setopt(c, CURLOPT_HEADERFUNCTION, on_head); curl_easy_setopt(c, CURLOPT_HEADERDATA, t);
  curl_easy_setopt(c, CURLOPT_TIMEOUT, soon ? 12L : 120L); curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, soon ? 6L : 15L); curl_easy_setopt(c, CURLOPT_ACCEPT_ENCODING, ""); curl_easy_setopt(c, CURLOPT_PRIVATE, t); curl_easy_setopt(c, CURLOPT_ERRORBUFFER, t->err);
  curl_easy_setopt(c, CURLOPT_PIPEWAIT, far ? 0L : 1L); curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
  // A connection that is open already was not checked.
  if (far) { curl_easy_setopt(c, CURLOPT_FRESH_CONNECT, 1L); curl_easy_setopt(c, CURLOPT_OPENSOCKETFUNCTION, outside); curl_easy_setopt(c, CURLOPT_OPENSOCKETDATA, t); }
  free(url); free(heads); trips++; curl_multi_add_handle(m, c); return 1;
}

static void serve(int door) {
  prctl(PR_SET_PDEATHSIG, 9); curl_global_init(CURL_GLOBAL_DEFAULT); CURLM *m = curl_multi_init(); for (int i = 0; i < PEERS; i++) peers[i].fd = -1;
  for (;;) {
    struct curl_waitfd w[PEERS + 1 + LOCALS]; int who[PEERS + 1 + LOCALS], n = 0, free_at = -1, ready = 0, run;
    for (int i = 0; i < PEERS; i++) if (peers[i].fd >= 0) { who[n] = i; w[n++] = (struct curl_waitfd){ peers[i].fd, CURL_WAIT_POLLIN, 0 }; } else free_at = i;
    int people = n; if (free_at >= 0) { who[n] = -1; w[n++] = (struct curl_waitfd){ door, CURL_WAIT_POLLIN, 0 }; }
    for (int i = 0; i < LOCALS; i++) if (locals[i].name) { who[n] = -2 - i; w[n++] = (struct curl_waitfd){ locals[i].out, CURL_WAIT_POLLIN, 0 }; }
    curl_multi_poll(m, w, n, 1000, &ready);
    int busy = trips || people; for (int i = 0; i < LOCALS; i++) if (locals[i].name) { feed(&locals[i]); if (locals[i].waits) busy = 1; for (Wait *x = locals[i].waits; x; x = x->next) if (time(NULL) - x->since > 120) { end(&locals[i], "no answer after 2 minutes"); break; } }
    static time_t last; if (busy || !last) last = time(NULL); if (time(NULL) - last >= 90) { for (int i = 0; i < LOCALS; i++) if (locals[i].name) end(&locals[i], ""); _exit(0); }
    for (int k = 0; k < n; k++) if (w[k].revents) {
      if (who[k] <= -2) { if (locals[-2 - who[k]].name) hear(&locals[-2 - who[k]]); continue; }
      if (who[k] == -1) { int fd = accept4(door, NULL, NULL, SOCK_CLOEXEC); if (fd >= 0) { peers[free_at].fd = fd; peers[free_at].gen = ++gens; } continue; }
      Peer *p = &peers[who[k]]; if (p->fd < 0) continue; char b[65536]; ssize_t g = recv(p->fd, b, sizeof b, 0);
      if (g <= 0 || !add(&p->in, b, g)) { if (!(g < 0 && errno == EINTR)) leave(p); continue; }
      int r; do r = take(m, who[k]); while (r > 0); if (r < 0) leave(p);
    }
    curl_multi_perform(m, &run); CURLMsg *g; int left;
    while ((g = curl_multi_info_read(m, &left))) if (g->msg == CURLMSG_DONE) {
      CURL *c = g->easy_handle; CURLcode e = g->data.result; Trip *t; long s = 0; curl_easy_getinfo(c, CURLINFO_PRIVATE, &t); curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &s);
      if (e != CURLE_OK) { s = 0; const char *why = t->inner ? "a private address" : *t->err ? t->err : curl_easy_strerror(e); t->body.n = 0; add(&t->body, why, strlen(why)); }
      back(t, s); curl_multi_remove_handle(m, c); curl_easy_cleanup(c); drop(t);
    }
  }
}

int main(void) { serve(3); }

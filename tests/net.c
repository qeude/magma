// For tests/sources.py, before the C library of magma-fetch: names that end in .test come from a file, the public addresses 203.0.113.* are this machine, and
// one more certificate is known. Nothing of this is in what people install.
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <netdb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int getaddrinfo(const char *name, const char *port, const struct addrinfo *ask, struct addrinfo **out) {
  int (*real)(const char *, const char *, const struct addrinfo *, struct addrinfo **) = dlsym(RTLD_NEXT, "getaddrinfo");
  size_t n = name ? strlen(name) : 0; if (n < 5 || strcmp(name + n - 5, ".test")) return real(name, port, ask, out);
  FILE *f = fopen(getenv("TEST_HOSTS"), "r"); char a[64], h[128]; struct addrinfo **end = out; *out = NULL;
  while (f && fscanf(f, "%63s %127s", a, h) == 2) if (!strcmp(h, name) && !real(a, port, ask, end)) while (*end) end = &(*end)->ai_next;
  if (f) fclose(f);
  return *out ? 0 : EAI_NONAME;
}
static struct sockaddr_in said[1024];   // what each connection was asked to reach
int connect(int fd, const struct sockaddr *a, socklen_t n) {
  int (*real)(int, const struct sockaddr *, socklen_t) = dlsym(RTLD_NEXT, "connect"); struct sockaddr_in b;
  if (fd >= 0 && fd < 1024) said[fd].sin_family = 0;
  if (a->sa_family == AF_INET && (memcpy(&b, a, sizeof b), ntohl(b.sin_addr.s_addr) >> 8 == 0xCB0071)) { if (fd < 1024) said[fd] = b; b.sin_addr.s_addr = htonl(INADDR_LOOPBACK); return real(fd, (void *)&b, sizeof b); }
  return real(fd, a, n);
}
// An older libcurl, as in Debian 12, asks the system where a connection leads.
int getpeername(int fd, struct sockaddr *a, socklen_t *n) {
  int (*real)(int, struct sockaddr *, socklen_t *) = dlsym(RTLD_NEXT, "getpeername"); socklen_t room = *n; int r = real(fd, a, n);
  if (!r && a->sa_family == AF_INET && fd < 1024 && said[fd].sin_family) memcpy(a, &said[fd], room < sizeof said[fd] ? room : sizeof said[fd]);
  return r;
}
static FILE *opened(const char *which, const char *path, const char *mode) {
  FILE *(*real)(const char *, const char *) = dlsym(RTLD_NEXT, which); const char *ours = getenv("TEST_CA");
  return real(ours && strstr(path, "ca-certificates.crt") ? ours : path, mode);
}
FILE *fopen(const char *path, const char *mode) { return opened("fopen", path, mode); }
FILE *fopen64(const char *path, const char *mode) { return opened("fopen64", path, mode); }

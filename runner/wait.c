// Waits for a question at almost no cost, and only then starts what answers it. magma-wait SOCKET PROGRAM
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int n, char **a) {
  struct sockaddr_un s = { .sun_family = AF_UNIX }; if (n != 3 || strlen(a[1]) >= sizeof s.sun_path) return 2;
  prctl(PR_SET_PDEATHSIG, SIGKILL); umask(077); strcpy(s.sun_path, a[1]); unlink(a[1]);
  int door = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0); if (bind(door, (void *)&s, sizeof s) || listen(door, 64)) return 1;
  for (;;) {
    struct pollfd p = { door, POLLIN, 0 }; if (poll(&p, 1, -1) < 0) continue;
    pid_t k = fork();
    if (!k) { if (door == 3) fcntl(3, F_SETFD, 0); else dup2(door, 3); execl(a[2], a[2], (char *)0); _exit(127); }
    int st = 0; if (k > 0) while (waitpid(k, &st, 0) < 0 && errno == EINTR) continue;
    if (k < 0 || st) sleep(1);   // it does not start: no hurry
  }
}

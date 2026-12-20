/* Optional Linux/GLX measurement. Count actual buffer swaps per drawable. */
#define _GNU_SOURCE
#include <GL/glx.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

struct view {
    GLXDrawable drawable;
    double start;
    unsigned frames;
};

static struct view views[32];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t init = PTHREAD_ONCE_INIT;
static void (*real_swap)(Display *, GLXDrawable);
static void (*query_drawable)(Display *, GLXDrawable, int, unsigned *);

static void resolve_functions(void)
{
    real_swap = dlsym(RTLD_NEXT, "glXSwapBuffers");
    query_drawable = dlsym(RTLD_NEXT, "glXQueryDrawable");
}

void glXSwapBuffers(Display *display, GLXDrawable drawable)
{
    pthread_once(&init, resolve_functions);
    if (!real_swap) {
        return;
    }
    real_swap(display, drawable);
    struct timespec clock_time;
    clock_gettime(CLOCK_MONOTONIC, &clock_time);
    double now = clock_time.tv_sec + clock_time.tv_nsec / 1e9;
    pthread_mutex_lock(&lock);
    for (unsigned i = 0; i < sizeof(views) / sizeof(views[0]); ++i) {
        struct view *view = &views[i];
        if (view->drawable == 0) {
            view->drawable = drawable;
            view->start = now;
        }
        if (view->drawable != drawable) {
            continue;
        }
        ++view->frames;
        double elapsed = now - view->start;
        if (elapsed >= 1.0) {
            unsigned width = 0, height = 0;
            if (query_drawable) {
                query_drawable(display, drawable, GLX_WIDTH, &width);
                query_drawable(display, drawable, GLX_HEIGHT, &height);
            }
            fprintf(stderr, "GLX_FPS drawable=%lu width=%u height=%u swaps=%u seconds=%.6f fps=%.3f\n",
                    (unsigned long)drawable, width, height, view->frames,
                    elapsed, view->frames / elapsed);
            view->start = now;
            view->frames = 0;
        }
        break;
    }
    pthread_mutex_unlock(&lock);
}

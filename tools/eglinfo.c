#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint maj, min;
    if (!eglInitialize(d, &maj, &min)) { printf("eglInitialize failed\n"); return 1; }
    printf("EGL_VERSION=%s\nEGL_VENDOR=%s\n", eglQueryString(d, EGL_VERSION), eglQueryString(d, EGL_VENDOR));
    const char *e = eglQueryString(d, EGL_EXTENSIONS);
    const char *keys[] = {"scrgb", "bt2020", "display_p3", "COLORSPACE", "colorspace", "fp16", "FLOAT", "10", "pixel_format", "native_buffer", "image_native", "surface_compression", "AFBC", "HDR", "hdr", NULL};
    printf("-- interesting EGL extensions --\n");
    char buf[8192]; strncpy(buf, e ? e : "", sizeof(buf)-1); buf[sizeof(buf)-1] = 0;
    char *tok = strtok(buf, " ");
    while (tok) {
        for (int i = 0; keys[i]; i++) if (strstr(tok, keys[i])) { printf("  %s\n", tok); break; }
        tok = strtok(NULL, " ");
    }
    EGLint n = 0;
    eglGetConfigs(d, NULL, 0, &n);
    printf("total configs=%d\n", n);
    EGLConfig cfgs[512];
    if (n > 512) n = 512;
    eglGetConfigs(d, cfgs, n, &n);
    for (int i = 0; i < n; i++) {
        EGLint surf=0, r=0, g=0, b=0, a=0, ct=0, nid=0, sb=0, id=0;
        eglGetConfigAttrib(d, cfgs[i], EGL_SURFACE_TYPE, &surf);
        eglGetConfigAttrib(d, cfgs[i], EGL_RED_SIZE, &r);
        eglGetConfigAttrib(d, cfgs[i], EGL_GREEN_SIZE, &g);
        eglGetConfigAttrib(d, cfgs[i], EGL_BLUE_SIZE, &b);
        eglGetConfigAttrib(d, cfgs[i], EGL_ALPHA_SIZE, &a);
        eglGetConfigAttrib(d, cfgs[i], EGL_CONFIG_ID, &id);
#ifdef EGL_COLOR_COMPONENT_TYPE_EXT
        eglGetConfigAttrib(d, cfgs[i], EGL_COLOR_COMPONENT_TYPE_EXT, &ct);
#endif
#ifdef EGL_NATIVE_VISUAL_ID
        eglGetConfigAttrib(d, cfgs[i], EGL_NATIVE_VISUAL_ID, &nid);
#endif
        eglGetConfigAttrib(d, cfgs[i], EGL_SAMPLES, &sb);
        if (!(surf & (EGL_WINDOW_BIT|EGL_PBUFFER_BIT))) continue;
        if (r >= 10 || g >= 10 || b >= 10 || ct == 0x30F0 /*FLOAT*/ || a >= 10) {
            printf("cfg id=%d R%dG%dB%dA%d type=%s win=%d pb=%d nid=0x%x samples=%d\n", id, r, g, b, a,
                   ct == 0x30F0 ? "FLOAT" : ct == 0x30E0 ? "FIXED" : "?", (surf & EGL_WINDOW_BIT) ? 1 : 0,
                   (surf & EGL_PBUFFER_BIT) ? 1 : 0, nid, sb);
        }
    }
    eglTerminate(d);
    return 0;
}

#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static const char *VS =
    "attribute vec2 p; void main(){ gl_Position=vec4(p,0.0,1.0); }\n";
static const char *FS =
    "precision highp float; uniform float t;\n"
    "void main(){\n"
    "  float a=0.0; vec2 uv=gl_FragCoord.xy*0.01+t;\n"
    "  for(int i=0;i<512;i++){ float f=float(i); a+=sin(uv.x*f)*cos(uv.y*f); uv+=vec2(a)*0.0001; }\n"
    "  gl_FragColor=vec4(fract(a), fract(uv.x), fract(uv.y), 1.0);\n"
    "}\n";

static GLuint sh(GLenum ty, const char *src) {
    GLuint s = glCreateShader(ty);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char log[512]; glGetShaderInfoLog(s, sizeof log, NULL, log); fprintf(stderr, "shader: %s\n", log); }
    return s;
}

int main(int argc, char **argv) {
    int secs = argc > 1 ? atoi(argv[1]) : 8;
    EGLDisplay dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint maj, min;
    if (!eglInitialize(dpy, &maj, &min)) { fprintf(stderr, "eglInitialize failed\n"); return 1; }
    EGLint cfg_attr[] = { EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8,
                          EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_DEPTH_SIZE, 0, EGL_NONE };
    EGLConfig cfg; EGLint n = 0;
    eglChooseConfig(dpy, cfg_attr, &cfg, 1, &n);
    if (n < 1) { fprintf(stderr, "no config\n"); return 1; }
    EGLint pb[] = { EGL_WIDTH, 1280, EGL_HEIGHT, 720, EGL_NONE };
    EGLSurface surf = eglCreatePbufferSurface(dpy, cfg, pb);
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLint ctx_attr[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    EGLContext ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, ctx_attr);
    if (!eglMakeCurrent(dpy, surf, surf, ctx)) { fprintf(stderr, "makeCurrent failed\n"); return 1; }
    fprintf(stderr, "GL_RENDERER=%s\nGL_VERSION=%s\n", glGetString(GL_RENDERER), glGetString(GL_VERSION));
    GLuint prog = glCreateProgram(), v = sh(GL_VERTEX_SHADER, VS), f = sh(GL_FRAGMENT_SHADER, FS);
    glAttachShader(prog, v); glAttachShader(prog, f); glLinkProgram(prog); glUseProgram(prog);
    GLint ut = glGetUniformLocation(prog, "t");
    float quad[] = { -1,-1, 1,-1, -1,1, 1,1 };
    GLint up = glGetAttribLocation(prog, "p");
    glEnableVertexAttribArray(up);
    glVertexAttribPointer(up, 2, GL_FLOAT, GL_FALSE, 0, quad);
    struct timespec t0, t;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    long frames = 0;
    for (;;) {
        clock_gettime(CLOCK_MONOTONIC, &t);
        double el = (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) / 1e9;
        if (el > secs) break;
        for (int k = 0; k < 20; k++) {
            glUniform1f(ut, (float)el + k * 0.01f);
            glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
            frames++;
        }
        glFinish();
    }
    fprintf(stderr, "done frames=%ld in %.1fs\n", frames, (double)secs);
    eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglTerminate(dpy);
    return 0;
}

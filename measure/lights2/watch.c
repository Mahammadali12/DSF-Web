// Independent X11 monitor. Only log the test window and aggregate overlap.
// The root child list is in bottom-to-top stacking order.
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
static Display *d;
static Window root;
static int gone(Display *dp,XErrorEvent *e){return 0;}
static double now(void){
    struct timespec t;
    clock_gettime(CLOCK_REALTIME,&t);
    return t.tv_sec*1000.+t.tv_nsec/1e6;
}
static int name_matches(Window w,const char *title){
    Atom type;
    int bits;
    unsigned long count,left;
    unsigned char *s=0;
    XGetWindowProperty(d,w,XInternAtom(d,"_NET_WM_NAME",False),0,96,False,
                       AnyPropertyType,&type,&bits,&count,&left,&s);
    int ok=s && bits==8 && strstr((char*)s,title);
    if(s)XFree(s);
    return ok;
}
static int focus(Window w){
    Window f;
    int mode;
    XGetInputFocus(d,&f,&mode);
    for(int i=0;f && f!=PointerRoot && f!=root && i<10;i++){
        if(f==w)return 1;
        Window r,p,*list;
        unsigned n;
        if(!XQueryTree(d,f,&r,&p,&list,&n))break;
        if(list)XFree(list);
        f=p;
    }
    return 0;
}
int main(int argc,char **argv){
    d=XOpenDisplay(NULL);
    if(!d || argc!=2)return 1;
    root=DefaultRootWindow(d);
    XSetErrorHandler(gone);
    Window w=0;
    Atom active=XInternAtom(d,"_NET_ACTIVE_WINDOW",False);
    printf("unix_ms,focus,visible,overlaps,visibility_event,focus_out\n");
    fflush(stdout);
    for(;;usleep(10000)){
        if(!w){
            Atom type;
            int bits;
            unsigned long count,left;
            unsigned char *s=NULL;
            XGetWindowProperty(d,root,active,0,1,False,XA_WINDOW,&type,&bits,&count,&left,&s);
            Window a=s && count?*(Window*)s:0;
            if(s)XFree(s);
            if(!a || !name_matches(a,argv[1]))continue;
            w=a;
            XSelectInput(d,w,VisibilityChangeMask|FocusChangeMask|StructureNotifyMask);
        }
        Window r,p,*list;
        unsigned n;
        int overlaps=0,found=0,obscured=0,blur=0;
        XWindowAttributes a,b;
        if(!XGetWindowAttributes(d,w,&a))return 0;
        if(!XQueryTree(d,root,&r,&p,&list,&n))return 1;
        for(unsigned i=0;i<n;i++){
            if(list[i]==w){found=1;continue;}
            if(!found || !XGetWindowAttributes(d,list[i],&b) ||
               b.map_state!=IsViewable || b.class!=InputOutput)continue;
            if(b.x<a.x+a.width && b.y<a.y+a.height &&
               b.x+b.width>a.x && b.y+b.height>a.y)overlaps++;
        }
        if(list)XFree(list);
        int focused=focus(w);
        while(XPending(d)){
            XEvent e;
            XNextEvent(d,&e);
            if(e.type==VisibilityNotify && e.xvisibility.state!=VisibilityUnobscured)
                obscured=e.xvisibility.state;
            if(e.type==FocusOut && e.xfocus.detail!=NotifyInferior)blur++;
        }
        int visible=found && a.map_state==IsViewable && a.width>=800 && a.height>=450 &&
                    a.x>=0 && a.y>=0 && a.x+a.width<=DisplayWidth(d,DefaultScreen(d)) &&
                    a.y+a.height<=DisplayHeight(d,DefaultScreen(d));
        printf("%.3f,%d,%d,%d,%d,%d\n",now(),focused,visible,overlaps,obscured,blur);
        fflush(stdout);
    }
}

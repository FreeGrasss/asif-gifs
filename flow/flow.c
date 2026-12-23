/* The moving wind: colours from one field, lines of air from another. Called for every picture by flow.py. gcc -O3 -march=native -ffast-math -shared -fPIC */
#include <math.h>
#include <stdlib.h>
#include <string.h>
static unsigned long long st = 88172645463325252ULL;
static inline float rnd(void){ st^=st<<13; st^=st>>7; st^=st<<17; return (st>>40)*(1.f/16777216.f); }
static inline float bil(const float*a,int gw,int gh,float x,float y){ if(x<0)x=0; if(y<0)y=0; if(x>gw-1.001f)x=gw-1.001f; if(y>gh-1.001f)y=gh-1.001f; int i=(int)y,j=(int)x; float fy=y-i,fx=x-j; const float*p=a+i*gw+j; return (p[0]*(1-fx)+p[1]*fx)*(1-fy)+(p[gw]*(1-fx)+p[gw+1]*fx)*fy; }
/* colours: field on a coarse grid (gw x gh) blown up to w x h; lut has n colours from lo to hi */
void paint(unsigned char*out,int w,int h,const float*a,int gw,int gh,const unsigned char*lut,int n,float lo,float hi){
  float s=(n-1)/(hi-lo),kx=(float)gw/w,ky=(float)gh/h;
  for(int y=0;y<h;y++) for(int x=0;x<w;x++){ float v=(bil(a,gw,gh,(x+.5f)*kx-.5f,(y+.5f)*ky-.5f)-lo)*s; if(v<0)v=0; if(v>n-1.001f)v=n-1.001f; int i=(int)v; float f=v-i; const unsigned char*p=lut+3*i; unsigned char*o=out+4*(y*w+x); for(int k=0;k<3;k++) o[2-k]=(unsigned char)(p[k]*(1-f)+p[k+3]*f+.5f); o[3]=255; } }
void seed(float*p,int n,int w,int h,float life){ for(int i=0;i<n;i++){ p[4*i]=rnd()*w; p[4*i+1]=rnd()*h; p[4*i+2]=rnd()*life; p[4*i+3]=0; } }
static void line(float*t,int w,int h,float x0,float y0,float x1,float y1,float r,float v){
  int a=(int)floorf(fminf(x0,x1)-r-1),b=(int)ceilf(fmaxf(x0,x1)+r+1),c=(int)floorf(fminf(y0,y1)-r-1),d=(int)ceilf(fmaxf(y0,y1)+r+1); if(a<0)a=0; if(c<0)c=0; if(b>=w)b=w-1; if(d>=h)d=h-1;
  float dx=x1-x0,dy=y1-y0,l=dx*dx+dy*dy+1e-6f;
  for(int y=c;y<=d;y++) for(int x=a;x<=b;x++){ float q=((x-x0)*dx+(y-y0)*dy)/l; q=q<0?0:q>1?1:q; float ex=x-x0-q*dx,ey=y-y0-q*dy,g=r+.5f-sqrtf(ex*ex+ey*ey); if(g<=0)continue; if(g>1)g=1; g*=v; float*o=t+y*w+x; if(g>*o)*o=g; } }
/* one step: every particle moves with the wind (u,v: pixels per step on the coarse grid), the old lines fade */
void step(float*t,int w,int h,float*p,int n,const float*u,const float*v,int gw,int gh,float fade,float life,float r,float vmin,float vmax){
  for(int i=0;i<w*h;i++) t[i]*=fade; float kx=(float)gw/w,ky=(float)gh/h;
  for(int i=0;i<n;i++){ float*q=p+4*i; if(q[2]>=life||q[0]<0||q[1]<0||q[0]>=w||q[1]>=h){ q[0]=rnd()*w; q[1]=rnd()*h; q[2]=0; }
    float a=bil(u,gw,gh,q[0]*kx,q[1]*ky),b=bil(v,gw,gh,q[0]*kx,q[1]*ky),mx=q[0]+a*.5f,my=q[1]+b*.5f; a=bil(u,gw,gh,mx*kx,my*ky); b=bil(v,gw,gh,mx*kx,my*ky);
    float x=q[0]+a,y=q[1]+b,s=sqrtf(a*a+b*b),k=(s-vmin)/(vmax-vmin); k=k<0?0:k>1?1:k; float in=q[2]/(.15f*life); if(in>1)in=1; line(t,w,h,q[0],q[1],x,y,r*(.7f+.6f*k),in*(.28f+.72f*k)); q[0]=x; q[1]=y; q[2]+=1; } }
void glow(unsigned char*o,const float*t,int n){ for(int i=0;i<n;i++){ float a=t[i]; if(a<.01f)continue; a*=.86f; for(int k=0;k<3;k++) o[4*i+k]=(unsigned char)(o[4*i+k]*(1-a)+255*a); } }

/* ice of two days (bytes: 0 land, 1 no ice, 2 to 255 the value), a = how far to the second day; lut: 256 colours */
void ice(unsigned char*out,int n,const unsigned char*A,const unsigned char*B,float a,const unsigned char*lut,const unsigned char*land,const unsigned char*sea,int none){
  for(int i=0;i<n;i++){ unsigned char*o=out+4*i,p=A[i],q=B[i]; o[3]=255; if(!p||!q){ o[0]=land[2]; o[1]=land[1]; o[2]=land[0]; continue; }
    float w=(p>1)*(1-a)+(q>1)*a,v=(p>1?p:none)*(1-a)+(q>1?q:none)*a; int k=(int)v; if(k>254)k=254; float f=v-k; const unsigned char*c=lut+3*k; for(int j=0;j<3;j++) o[2-j]=(unsigned char)((c[j]*(1-f)+c[j+3]*f)*w+sea[j]*(1-w)+.5f); } }
void tint(unsigned char*o,const float*t,int n,const unsigned char*c,float s){ for(int i=0;i<n;i++){ float a=t[i]; if(a<.01f)continue; a*=s; for(int k=0;k<3;k++) o[4*i+2-k]=(unsigned char)(o[4*i+2-k]*(1-a)+c[k]*a); } }

/* the sea floor, with the leads of two days on it: the more the ice opens, the brighter */
void floor_leads(unsigned char*out,int n,const unsigned char*bg,const unsigned char*A,const unsigned char*B,float a,float from,float full,const unsigned char*edge){
  for(int i=0;i<n;i++){ unsigned char*o=out+4*i; const unsigned char*g=bg+3*i; float v=(A[i]>1?A[i]:129)*(1-a)+(B[i]>1?B[i]:129)*a,k=(v-from)/(full-from),w=((A[i]>1)*(1-a)+(B[i]>1)*a)*.24f; k=k<0?0:k>1?1:k; if(!A[i]||!B[i]) k=w=0; o[3]=255;
    for(int j=0;j<3;j++){ float c=g[j]*(1-w)+255*w; o[2-j]=(unsigned char)(c*(1-k)+edge[j]*k+.5f); } } }

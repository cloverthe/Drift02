#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#define API __declspec(dllexport)
typedef unsigned char byte;
typedef uint64_t U;
extern U sad16(const byte*,const byte*,size_t),sad32(const byte*,const byte*,size_t),sad64(const byte*,const byte*,size_t);
extern int patch8(const byte*,const byte*,size_t);
API int lanes(void){
    if(__builtin_cpu_supports("avx512bw") && __builtin_cpu_supports("avx2")) return 64;
    return __builtin_cpu_supports("avx2")?32:16;
}
API U distance_bytes(const byte*a,const byte*b,size_t n,int width){
    int w=lanes();
    if(width<w) w=width>=32?32:16;
    size_t k=n-n%w;
    U sum=0;
    if(k) sum=(w==64?sad64:w==32?sad32:sad16)(a,b,k);
    for(;k<n;k++) sum+=abs(a[k]-b[k]);
    return sum;
}
API U sad(const byte*a,const byte*b,size_t n,size_t off){
    return distance_bytes(a,b+off,n,64);
}
enum {W=256,H=144,N=W*H};
// All image functions take contiguous 256 x 144 grayscale planes.
API void features(const byte*a,double*out){
    int hist[256]={0};
    for(int i=0;i<N;i++) hist[a[i]]++;
    double entropy=0,edge=0;
    for(int i=0;i<256;i++) if(hist[i]){
        double p=hist[i]/(double)N;
        entropy-=p*log2(p);
    }
    for(int y=1;y<H-1;y++) for(int x=1;x<W-1;x++){
        const byte*p=a+y*W+x;
        int dx=p[1-W]+2*p[1]+p[1+W]-p[-1-W]-2*p[-1]-p[-1+W];
        int dy=p[W-1]+2*p[W]+p[W+1]-p[-W-1]-2*p[-W]-p[-W+1];
        edge+=sqrt(dx*dx+dy*dy);
    }
    // Separable orthonormal DCT-II. Exclude DC from the energy ratio.
    double basis[8][8],hi=0,ac=0;
    for(int u=0;u<8;u++) for(int x=0;x<8;x++)
        basis[u][x]=(u?.5:sqrt(.125))*cos(3.141592653589793*(2*x+1)*u/16);
    for(int y=0;y<H;y+=8) for(int x=0;x<W;x+=8){
        double t[8][8]={0};
        for(int j=0;j<8;j++) for(int u=0;u<8;u++)
            for(int i=0;i<8;i++) t[j][u]+=basis[u][i]*a[(y+j)*W+x+i];
        for(int v=0;v<8;v++) for(int u=0;u<8;u++) if(u+v){
            double z=0;
            for(int j=0;j<8;j++) z+=basis[v][j]*t[j][u];
            ac+=z*z;
            if(u+v>=5) hi+=z*z;
        }
    }
    out[0]=entropy; out[1]=edge/((W-2)*(H-2)); out[2]=ac>1e-8?hi/ac:0;
}
// Penalized full search, +/-4 pixels, sampled every 16 pixels.
API double flow(const byte*a,const byte*b){
    double total=0; int count=0;
    for(int y=4;y<=H-12;y+=16) for(int x=4;x<=W-12;x+=16){
        int i=y*W+x,best=patch8(a+i,b+i,W),r=0;
        for(int j=-4;j<=4;j++) for(int k=-4;k<=4;k++){
            int cost=patch8(a+i,b+i+j*W+k,W)+12*(abs(j)+abs(k));
            if(cost<best){best=cost;r=j*j+k*k;}
        }
        total+=sqrt(r); count++;
    }
    return total/count;
}
API double ssim(const byte*a,const byte*b){
    double score=0;
    for(int y=0;y<H;y+=8) for(int x=0;x<W;x+=8){
        double u=0,v=0,uu=0,vv=0,uv=0;
        for(int j=0;j<8;j++) for(int k=0;k<8;k++){
            int i=(y+j)*W+x+k;
            double p=a[i],q=b[i];
            u+=p;v+=q;uu+=p*p;vv+=q*q;uv+=p*q;
        }
        u/=64; v/=64;
        score+=(2*u*v+6.5025)*(2*(uv/64-u*v)+58.5225)/
            ((u*u+v*v+6.5025)*((uu+vv)/64-u*u-v*v+58.5225));
    }
    return score/(N/64);
}

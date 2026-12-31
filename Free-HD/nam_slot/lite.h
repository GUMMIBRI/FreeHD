/* Free HD, fixed 3-channel A2 profile. No allocator, filesystem or operating system.
   Caller zeroes the state and validates the exact architecture before processing.
   Serialized coefficients follow NAM Core's MIT-licensed WaveNet layout. */
#ifndef FREEHD_LITE_H
#define FREEHD_LITE_H
enum { FH_TAPS=6354, FH_WEIGHTS=1871 };
typedef struct {
    float history[FH_TAPS + 16][3];
    int cursor[24];
} FH_State;

static float fh_step(FH_State *s, const float *w, float x) {
    static const int dilation[23]={1,3,7,17,41,101,239,1,3,7,17,41,101,239,1,13,1,3,7,17,41,101,239};
    float v[3]={x*w[0],x*w[1],x*w[2]}, sum[3]={0,0,0};
    int l,j,t,i,base=0;
    w+=3;
    for(l=0;l<23;l++){
        const int k=(l==14||l==15)?15:6, d=dilation[l], span=(k-1)*d+1;
        int at=s->cursor[l];
        float a[3];
        for(j=0;j<3;j++)s->history[base+at][j]=v[j];
        if(++at==span)at=0;
        s->cursor[l]=at;
        for(i=0;i<3;i++)a[i]=w[k*9+i];
        for(t=0;t<k;t++){
            const float *p=s->history[base+at];
            for(i=0;i<3;i++){
                const float *q=w+i*3*k+t;
                a[i]+=p[0]*q[0]+p[1]*q[k]+p[2]*q[2*k];
            }
            at+=d;
            if(at>=span)at-=span;
        }
        w+=k*9+3;
        for(i=0;i<3;i++){
            a[i]+=w[i]*x;
            if(a[i]<0)a[i]*=0.01f;
            sum[i]+=a[i];
        }
        w+=3;
        /* No layer consumes the final residual. */
        if(l!=22)for(i=0;i<3;i++)
            v[i]+=w[9+i]+a[0]*w[i*3]+a[1]*w[i*3+1]+a[2]*w[i*3+2];
        w+=12;
        base+=span;
    }
    {
        int at=s->cursor[23];
        float y=w[48];
        for(j=0;j<3;j++)s->history[base+at][j]=sum[j];
        s->cursor[23]=(at+1)&15;
        for(t=0;t<16;t++){
            at=(at+1)&15;
            for(j=0;j<3;j++)y+=w[j*16+t]*s->history[base+at][j];
        }
        return y*w[49];
    }
}
#endif

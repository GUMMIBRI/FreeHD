#include "lite.h"
__declspec(dllexport) float process_one(FH_State *s,const float *w,float input){
    return fh_step(s,w,input);
}

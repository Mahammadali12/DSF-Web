// Freestanding math for raylib's circle and texture code. Link the same
// implementation in the original and direct Wasm, without host math imports.
#define PI_D 3.14159265358979323846
static double sine(double x){
    if(!(x>=-8 && x<=10))__builtin_trap();
    if(x>PI_D)x-=2*PI_D;
    if(x<-PI_D)x+=2*PI_D;
    if(x>PI_D/2)x=PI_D-x;
    if(x<-PI_D/2)x=-PI_D-x;
    double term=x,sum=x;
    for(int i=2;i<=18;i+=2){
        term*=(-x*x)/(i*(i+1));
        sum+=term;
    }
    return sum;
}
float sinf(float x){return (float)sine(x);}
float cosf(float x){return (float)sine(x+PI_D/2);}
float ceilf(float x){
    if(!(x>=-1000000 && x<=1000000))__builtin_trap();
    int n=(int)x;
    return (float)(n+(x>n));
}
float powf(float x,float y){
    if(y!=2)__builtin_trap();
    return x*x;
}
float acosf(float x){
    if(!(x>=-1 && x<=1))__builtin_trap();
    double z=(1.0-__builtin_fabsf(x))*.5;
    double term=__builtin_sqrt(z),sum=term;
    for(int i=1;i<=49;i+=2){
        term*=z*(i*i)/((i+1)*(i+2));
        sum+=term;
    }
    return (float)(x<0?PI_D-2*sum:2*sum);
}

// Explicit full-range ST 2084 / BT.2020 presentation only.
// Absolute luminance in nits. No assumptions based on texture format alone.
bool pqFinite(float x){return (asuint(x)&0x7f800000u)!=0x7f800000u;}
bool pqValid(float3 v){return all((asuint(v)&0x7f800000u)!=0x7f800000u)&&all(v>=0)&&all(v<=1);}
static const float M1=2610.0/16384.0,M2=2523.0/32.0,C1=3424.0/4096.0,C2=2413.0/128.0,C3=2392.0/128.0;
float3 pqDecode(float3 c){
 float3 p=pow(saturate(c),1.0/M2);
 return 10000.0*pow(max(p-C1,0)/max(C2-C3*p,1e-6),1.0/M1);
}
float3 pqEncode(float3 n){
 float3 p=pow(saturate(n/10000.0),M1);
 return pow((C1+C2*p)/(1+C3*p),M2);
}

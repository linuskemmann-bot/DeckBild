// Only for host-confirmed scene-linear Rec.709, stored=scene*preExposure.
// This is an experimental luminance bridge, not an HDR-trained model.
bool finite1(float x){return (asuint(x)&0x7f800000u)!=0x7f800000u;}
bool finite3(float3 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
bool exposureOK(float p){return finite1(p)&&p>=1.0/1024&&p<=1024;}
float enc(float x){return x<=.0031308?12.92*x:1.055*pow(x,1.0/2.4)-.055;}
float dec(float x){return x<=.04045?x/12.92:pow((x+.055)/1.055,2.4);}
float3 decode(float3 x){return float3(dec(x.r),dec(x.g),dec(x.b));}
bool prepare(float3 stored,float exposure,out float3 code){
    code=0;
    [branch] if(!exposureOK(exposure)||!finite3(stored)||any(stored<0)||any(stored>65504))return false;
    float3 scene=stored/exposure;
    float peak=max(scene.r,max(scene.g,scene.b));
    [branch] if(!finite1(peak)||peak>65504)return false;
    float3 c=scene/(1+peak);
    code=float3(enc(c.r),enc(c.g),enc(c.b));
    return true;
}
float3 applyGain(float3 stored,float3 code,float3 delta){
    const float3 lum=float3(.2126,.7152,.0722);
    float old=dot(decode(code),lum);
    [branch] if(old<.002||all(delta==0))return stored;
    float next=dot(decode(saturate(code+delta)),lum);
    float attenuation=saturate(old/.025)*saturate((1-old)/.2);
    float peak=max(stored.r,max(stored.g,stored.b));
    float maxGain=min(1.08,65504/peak);
    float gain=clamp(1+clamp(next/old-1,-.08,.08)*attenuation,.92,maxGain);
    return stored*gain;
}

// DeckBild Neural Realism 0.4.0. Original synthetic-trained 4-8-1 MLP.
// SDR only; approximates a luminance teacher, NOT DLSS or physical relighting.
texture2D DeckBildColor : COLOR;
sampler2D DeckBildSampler {
 Texture = DeckBildColor; MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT;
 AddressU = CLAMP; AddressV = CLAMP;
};
uniform float Strength < ui_type = "slider"; ui_min = 0.0; ui_max = 1.0; > = 0.35;
void DeckBildVS(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD0)
{
 uv = float2((id << 1) & 2, id & 2);
 pos = float4(uv * float2(2.0,-2.0) + float2(-1.0,1.0),0.0,1.0);
}
float Luma(float3 c) { return dot(c,float3(0.2126,0.7152,0.0722)); }
float Infer(float4 features)
{
    float h0 = max(0.0, dot(features, float4(-0.571729660, 0.676032543, 0.786630094, -0.312298656)) + (-0.414570451));
    float h1 = max(0.0, dot(features, float4(0.678712964, -1.697659969, 0.070516557, 0.328970253)) + (0.050777521));
    float h2 = max(0.0, dot(features, float4(0.583773971, -2.812613964, -0.221816391, 0.822569251)) + (-0.738496304));
    float h3 = max(0.0, dot(features, float4(-0.489287585, -1.082711577, -0.062696025, 0.702237129)) + (0.229930282));
    float h4 = max(0.0, dot(features, float4(0.401375830, 1.334198236, -0.346175581, 0.506766796)) + (-0.457170874));
    float h5 = max(0.0, dot(features, float4(0.645950139, -1.489917278, 0.441806793, -0.679174542)) + (0.048971668));
    float h6 = max(0.0, dot(features, float4(1.481608391, 0.464522243, 0.113264993, -0.298705250)) + (-0.391147107));
    float h7 = max(0.0, dot(features, float4(-0.167897761, -0.159151137, 0.014209390, -0.073978245)) + (-0.263385057));
    return clamp((-0.825196743)*h0 + (0.525723994)*h1 + (-1.126825452)*h2 + (0.456210703)*h3 + (0.894872487)*h4 + (1.342341900)*h5 + (-1.084751964)*h6 + (-0.105383806)*h7 + (-0.183630526),-1.0,1.0)*0.03;
}
float4 DeckBildPS(float4 pos : SV_Position,float2 uv : TEXCOORD0) : SV_Target
{
 float4 src=tex2D(DeckBildSampler,uv);
#if defined(BUFFER_COLOR_SPACE) && (BUFFER_COLOR_SPACE >= 2)
 return src;
#else
 if(Strength<=0.0 || any(src.rgb<0.0) || any(src.rgb>1.0)) return src;
 float y=Luma(src.rgb);
 if(y<=0.001 || y>=0.999) return src;
 float2 dx=float2(3.0*BUFFER_RCP_WIDTH,0);
 float2 dy=float2(0,3.0*BUFFER_RCP_HEIGHT);
 float4 n=float4(Luma(tex2D(DeckBildSampler,uv-dx).rgb),Luma(tex2D(DeckBildSampler,uv+dx).rgb),Luma(tex2D(DeckBildSampler,uv-dy).rgb),Luma(tex2D(DeckBildSampler,uv+dy).rgb));
 float mean=dot(n,float4(0.25,0.25,0.25,0.25));
 float lo=min(min(n.x,n.y),min(n.z,n.w));
 float hi=max(max(n.x,n.y),max(n.z,n.w));
 float edge=max(abs(lo-y),abs(hi-y));
 float delta=Infer(float4(y,4.0*(mean-y),4.0*edge,4.0*(hi-lo)));
 delta*=smoothstep(0.001,0.025,y)*(1.0-smoothstep(0.96,0.999,y));
 float peak=max(src.r,max(src.g,src.b));
 float gain=min(clamp((y+saturate(Strength)*delta)/y,0.85,1.15),1.0/max(peak,0.00001));
 return float4(src.rgb*gain,src.a);
#endif
}
technique DeckBildNeuralRealism { pass { VertexShader=DeckBildVS; PixelShader=DeckBildPS; } }

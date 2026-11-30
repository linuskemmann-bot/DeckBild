// DeckBild Local Light 0.2.0: experimental SDR, two spatial scales.
// Nine color samples, one pass, no depth, history or learned model.
// Original 5-tap Lite remains available.
texture2D DeckBildColor : COLOR;
sampler2D DeckBildSampler {
    Texture = DeckBildColor;
    MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT;
    AddressU = CLAMP; AddressV = CLAMP;
};
uniform float Strength <
    ui_type = "slider"; ui_min = 0.0; ui_max = 1.0;
> = 0.35;
void DeckBildVS(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD0)
{
    uv = float2((id << 1) & 2, id & 2);
    pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
}
float Luma(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
float4 DeckBildPS(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    float4 src = tex2D(DeckBildSampler, uv);
#if defined(BUFFER_COLOR_SPACE) && (BUFFER_COLOR_SPACE >= 2)
    return src;
#else
    float strength = saturate(Strength);
    if (strength <= 0.0 || any(src.rgb < 0.0) || any(src.rgb > 1.0)) return src;
    float2 dx = float2(BUFFER_RCP_WIDTH * 2.0, 0.0);
    float2 dy = float2(0.0, BUFFER_RCP_HEIGHT * 2.0);
    float y = Luma(src.rgb);
    float n = Luma(tex2D(DeckBildSampler, uv - dy).rgb);
    float s = Luma(tex2D(DeckBildSampler, uv + dy).rgb);
    float e = Luma(tex2D(DeckBildSampler, uv + dx).rgb);
    float w = Luma(tex2D(DeckBildSampler, uv - dx).rgb);
    float mean = (n+s+e+w)*0.25;
    float edge = max(max(abs(n-y),abs(s-y)),max(abs(e-y),abs(w-y)));
    float protect = 1.0-smoothstep(0.065,0.22,edge);
    float mid = smoothstep(0.025,0.16,y)*(1.0-smoothstep(0.72,0.98,y));
    float2 bx = dx*4.0, by = dy*4.0;
    float a = Luma(tex2D(DeckBildSampler,uv+bx+by).rgb);
    float b = Luma(tex2D(DeckBildSampler,uv+bx-by).rgb);
    float c = Luma(tex2D(DeckBildSampler,uv-bx+by).rgb);
    float d = Luma(tex2D(DeckBildSampler,uv-bx-by).rgb);
    // Edge-aware broad surround: exclude unrelated bright/dark surfaces.
    float4 broad = float4(a,b,c,d);
    float4 weights = 1.0-smoothstep(0.06,0.24,abs(broad-y));
    float surround = (dot(broad,weights)+y*0.5)/(dot(weights,float4(1,1,1,1))+0.5);
    float relief = clamp(mean-surround,-0.05,0.05)*0.36*protect*mid;
    float detail = clamp(y-mean,-0.035,0.035)*0.50*protect*mid;
    float fill = 0.075*y*(1-y)*(1-y)*mid*(1.0-smoothstep(0.30,0.75,surround));
    float highlight = -0.025*smoothstep(0.60,0.96,y)*(1.0-y);
    float delta = clamp(detail+relief+fill+highlight,-0.03,0.03);
    float peak = max(src.r,max(src.g,src.b));
    if (y < 0.00001) return src;
    float gain = min(clamp((y+strength*delta)/y,0.85,1.15),1.0/max(peak,0.00001));
    return float4(src.rgb*gain,src.a);
#endif
}
technique DeckBildLocalLight
{
    pass { VertexShader = DeckBildVS; PixelShader = DeckBildPS; }
}

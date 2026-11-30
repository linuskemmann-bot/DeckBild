// DeckBild Realism Lite 0.1.0 - experimental SDR-only postprocessing.
// No AI, depth buffer, history, extra render targets or game-file changes.
texture2D DeckBildColor : COLOR;
sampler2D DeckBildSampler {
    Texture = DeckBildColor;
    MinFilter = LINEAR;
    MagFilter = LINEAR;
    MipFilter = POINT;
    AddressU = CLAMP;
    AddressV = CLAMP;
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
    float mean = (n + s + e + w) * 0.25;
    float edge = max(max(abs(n-y),abs(s-y)),max(abs(e-y),abs(w-y)));
    float protect = 1.0 - smoothstep(0.08, 0.25, edge);
    float mid = smoothstep(0.02, 0.15, y) * (1.0 - smoothstep(0.72, 0.98, y));
    float detail = clamp(y - mean, -0.035, 0.035) * 0.65 * protect * mid;
    float fill = 0.055 * y * (1.0-y) * (1.0-y) * mid;
    float target = saturate(y + strength * (detail + fill));
    float peak = max(src.r, max(src.g, src.b));
    float gain = clamp(target / max(y, 0.00001), 0.85, 1.15);
    gain = min(gain, 1.0 / max(peak, 0.00001));
    if (y < 0.00001) return src;
    return float4(src.rgb * gain, src.a);
#endif
}
technique DeckBildRealismLite
{
    pass { VertexShader = DeckBildVS; PixelShader = DeckBildPS; }
}

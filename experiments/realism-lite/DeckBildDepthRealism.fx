// DeckBild Depth Realism 0.3.0 - ReShade research, SDR, offline only.
// Requires host ReShade.fxh and correctly configured generic depth.
// No vkBasalt support claim. Enable probe and validate BEFORE enabling effect.
#include "ReShade.fxh"

uniform bool DepthConfirmed < ui_label = "Depth manually validated (SDR only)"; > = false;
uniform float Strength < ui_type = "slider"; ui_min = 0.0; ui_max = 1.0; > = 0.35;
uniform float Radius < ui_type = "slider"; ui_min = 1.0; ui_max = 6.0; > = 3.0;

float DepthAt(float2 uv) { return ReShade::GetLinearizedDepth(saturate(uv)); }
bool ValidDepth(float z) { return z > 0.00001 && z < 0.995; }

float4 DepthProbePS(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
    float z = DepthAt(uv);
    if (!ValidDepth(z)) return float4(1,0,1,1);
    float v = saturate(log2(1.0 + 255.0*z)/8.0);
    return float4(v,v,v,1.0);
}

// A bounded screen-space contact-shadow approximation, not physical AO.
// Do not use before checking that visible silhouettes, motion, and depth
// alignment agree with the color frame at the chosen render scale.
float4 DepthRealismPS(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
    float4 color = tex2D(ReShade::BackBuffer, uv);
#if defined(BUFFER_COLOR_SPACE) && (BUFFER_COLOR_SPACE >= 2)
    return color;
#else
    if (!DepthConfirmed || Strength <= 0.0 || any(color.rgb < 0.0) || any(color.rgb > 1.0)) return color;
    float z = DepthAt(uv);
    if (!ValidDepth(z)) return color;
    float2 dx = float2(BUFFER_RCP_WIDTH * clamp(Radius,1.0,6.0),0);
    float2 dy = float2(0,BUFFER_RCP_HEIGHT * clamp(Radius,1.0,6.0));
    float4 depths = float4(DepthAt(uv+dx),DepthAt(uv-dx),DepthAt(uv+dy),DepthAt(uv-dy));
    if (!ValidDepth(depths.x) || !ValidDepth(depths.y) || !ValidDepth(depths.z) || !ValidDepth(depths.w)) return color;
    float4 diff = (z-depths)/max(z,0.001);
    // Suppress far disocclusions / foreground silhouettes.
    float4 response = smoothstep(0.005,0.04,diff)*(1.0-smoothstep(0.08,0.20,abs(diff)));
    // A continuous inclined plane should not be mistaken for contact shadow.
    float cx = max(0.0,(2.0*z-depths.x-depths.y)/max(z,0.001));
    float cy = max(0.0,(2.0*z-depths.z-depths.w)/max(z,0.001));
    float curvature = smoothstep(0.005,0.06,max(cx,cy));
    float occ = dot(response,float4(0.25,0.25,0.25,0.25))*curvature;
    float darken = 0.12*saturate(Strength)*saturate(occ);
    return float4(color.rgb*(1.0-darken),color.a);
#endif
}
technique DeckBildDepthProbe
{
    pass { VertexShader = PostProcessVS; PixelShader = DepthProbePS; }
}
technique DeckBildDepthRealism
{
    pass { VertexShader = PostProcessVS; PixelShader = DepthRealismPS; }
}

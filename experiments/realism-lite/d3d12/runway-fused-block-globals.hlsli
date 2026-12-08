// Review-only fused V11 depthwise + residual pointwise block.
// Exactly 16 lanes per pixel; source and destination ranges must be disjoint.
groupshared float blockDepth[128];

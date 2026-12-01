#pragma once
// Policy deliberately independent of DXGI/host. The caller must pass observed
// encoding from successful SetColorSpace1 and the actual buffer format match.
namespace realism {
enum class OutputEncoding { Unknown, SDR, ScRGB, PQ };
enum class OutputModel { Bypass, AxialSDR, DirectHDR };
constexpr OutputModel SelectOutputModel(bool authorized,OutputEncoding encoding,
    bool exactFormat,bool axialEmbedded,bool hdrEmbedded) noexcept {
    if(!authorized||!exactFormat)return OutputModel::Bypass;
    switch(encoding){
      case OutputEncoding::SDR:return axialEmbedded?OutputModel::AxialSDR:OutputModel::Bypass;
      case OutputEncoding::ScRGB:case OutputEncoding::PQ:return hdrEmbedded?OutputModel::DirectHDR:OutputModel::Bypass;
      default:return OutputModel::Bypass;
    }
}
}

#pragma once
// Research adapter for one existing host dispatch. The caller owns the list,
// lifetime, serialization and actual evidence. Never retry a recorded dispatch.
#include <type_traits>
#include <utility>
namespace realism::runway {
enum class DispatchDisposition { Bypass, RecordedRestored, RecordedRestoreFailed };
template<class R> struct DispatchResult { R status; DispatchDisposition disposition; };
// tryRecord must leave the command list untouched on false; after true it
// cannot fail back to the original path. dispatch and restore must not throw.
// A failed FSR return code is passed through, including when restore fails.
template<class Desc,class Record,class Dispatch,class Restore>
auto InvokeHostDispatch(const Desc& original,bool admitted,Record&& tryRecord,
                        Dispatch&& dispatch,Restore&& restore) noexcept {
 static_assert(std::is_nothrow_copy_constructible_v<Desc>);
 static_assert(noexcept(tryRecord(original,std::declval<Desc&>())));
 static_assert(noexcept(dispatch(original)));
 static_assert(noexcept(restore()));
 using R=decltype(dispatch(original));
 static_assert(std::is_trivially_copyable_v<R> && !std::is_void_v<R>);
 if(!admitted)return DispatchResult<R>{dispatch(original),DispatchDisposition::Bypass};
 Desc candidate=original;
 if(!tryRecord(original,candidate))return DispatchResult<R>{dispatch(original),DispatchDisposition::Bypass};
 const R result=dispatch(candidate);
 const bool restored=restore();
 return DispatchResult<R>{result,restored?DispatchDisposition::RecordedRestored:DispatchDisposition::RecordedRestoreFailed};
}
}

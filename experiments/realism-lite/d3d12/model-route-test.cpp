#include "model-route.h"
#include <iostream>
using namespace realism;
int main(){
 unsigned checked=0;
 for(unsigned e=0;e<4;e++)for(unsigned a=0;a<2;a++)for(unsigned f=0;f<2;f++)
 for(unsigned s=0;s<2;s++)for(unsigned h=0;h<2;h++){
   auto actual=SelectOutputModel(a,static_cast<OutputEncoding>(e),f,s,h);
   auto expected=OutputModel::Bypass;
   if(a&&f){if(e==1&&s)expected=OutputModel::AxialSDR;else if(e>=2&&h)expected=OutputModel::DirectHDR;}
   if(actual!=expected)return 1;
   ++checked;
 }
 std::cout<<"automatic_model_selection_cases="<<checked<<" unavailable_no_fallback=1\n";
}

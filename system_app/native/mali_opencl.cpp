#include "mali_opencl.h"
#include "ggml-backend-impl.h"
#include "ggml-cpu.h"
#define CL_TARGET_OPENCL_VERSION 200
#include <CL/cl.h>
#include <android/log.h>
#include <dlfcn.h>
#include <atomic>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <unordered_map>
#include <vector>

namespace {
#define FUNCTIONS(X) X(clGetPlatformIDs) X(clGetPlatformInfo) X(clGetDeviceIDs) X(clGetDeviceInfo) X(clCreateContext) X(clCreateCommandQueue) X(clCreateProgramWithSource) X(clBuildProgram) X(clGetProgramBuildInfo) X(clCreateKernel) X(clCreateBuffer) X(clSetKernelArg) X(clEnqueueNDRangeKernel) X(clEnqueueReadBuffer) X(clEnqueueWriteBuffer) X(clReleaseMemObject) X(clReleaseKernel) X(clReleaseProgram) X(clReleaseCommandQueue) X(clReleaseContext) X(clGetEventProfilingInfo) X(clReleaseEvent) X(clFinish)
struct API {
    void *library=nullptr;
#define DECLARE(name) decltype(&::name) name=nullptr;
    FUNCTIONS(DECLARE)
#undef DECLARE
    API(){
        library=dlopen("libOpenCL.so",RTLD_NOW|RTLD_LOCAL);if(!library)throw std::runtime_error("OPENCL_LIBRARY_UNAVAILABLE");
#define LOAD(name) name=reinterpret_cast<decltype(name)>(dlsym(library,#name));if(!name)throw std::runtime_error("OPENCL_SYMBOL_UNAVAILABLE");
        FUNCTIONS(LOAD)
#undef LOAD
    }
};
void check(cl_int code){if(code!=CL_SUCCESS)throw std::runtime_error("OPENCL_ERROR_"+std::to_string(-code));}
const char *source=R"CLC(
#pragma OPENCL EXTENSION cl_khr_fp16 : enable
inline float weight(__global const uchar *a, ulong base, int k, int kind, ulong stride) {
    if(kind==0) {ulong block=base+(ulong)(k/32)*34;return convert_float(*(__global const half*)(a+block))*(float)(*(__global const char*)(a+block+2+k%32));}
    if(kind==1)return convert_float(*(__global const half*)(a+base+(ulong)k*stride));
    return *(__global const float*)(a+base+(ulong)k*stride);
}
#define PARAMS __global const uchar *a, __global const uchar *b, __global float *out, int K, int N, int M, int kind, ulong as0, ulong as1, ulong as2, ulong as3, ulong bs0, ulong bs1, ulong bs2, ulong bs3, int a2, int a3, int b2, int b3
__kernel void cf_mm(PARAMS) {
    int row=get_group_id(0)*16+get_local_id(0), col=get_group_id(1)*16+get_local_id(1), batch=get_global_id(2);
    int lx=get_local_id(0), ly=get_local_id(1), tid=ly*16+lx;
    int i2=batch%b2, i3=batch/b2;
    ulong ab=(ulong)(i2/(b2/a2))*as2+(ulong)(i3/(b3/a3))*as3, bb=(ulong)i2*bs2+(ulong)i3*bs3;
    __local float wa[512], wb[512];float sum=0;
    for(int start=0;start<K;start+=32){
        for(int j=0;j<2;j++){
            int at=tid+j*256, r=get_group_id(0)*16+at/32, c=get_group_id(1)*16+at/32, k=start+at%32;
            wa[at]=(r<N&&k<K)?weight(a,ab+(ulong)r*as1,k,kind,as0):0;
            wb[at]=(c<M&&k<K)?*(__global const float*)(b+bb+(ulong)c*bs1+(ulong)k*bs0):0;
        }
        barrier(CLK_LOCAL_MEM_FENCE);
        #pragma unroll
        for(int k=0;k<32;k++)sum=fma(wa[lx*32+k],wb[ly*32+k],sum);
        barrier(CLK_LOCAL_MEM_FENCE);
    }
    if(row<N&&col<M)out[((ulong)batch*M+col)*N+row]=sum;
}
__kernel void cf_mv(PARAMS) {
    int lane=get_local_id(0), rlocal=get_local_id(1), row=get_group_id(0)*8+rlocal, batch=get_global_id(2);
    int i2=batch%b2,i3=batch/b2;
    ulong ab=(ulong)(i2/(b2/a2))*as2+(ulong)(i3/(b3/a3))*as3+(ulong)row*as1, bb=(ulong)i2*bs2+(ulong)i3*bs3;
    float sum=0;
    if(row<N){
        if(kind==0){
            for(int block=0;block<K/32;block++){
                ulong at=ab+(ulong)block*34;int k=block*32+lane*4;
                float scale=convert_float(*(__global const half*)(a+at));
                char4 q=vload4(0,(__global const char*)(a+at+2+lane*4));
                float4 v=(float4)(*(__global const float*)(b+bb+(ulong)k*bs0),*(__global const float*)(b+bb+(ulong)(k+1)*bs0),*(__global const float*)(b+bb+(ulong)(k+2)*bs0),*(__global const float*)(b+bb+(ulong)(k+3)*bs0));
                sum+=dot(convert_float4(q)*scale,v);
            }
        }else for(int k=lane;k<K;k+=8)sum=fma(weight(a,ab,k,kind,as0),*(__global const float*)(b+bb+(ulong)k*bs0),sum);
    }
    __local float sums[64];int idx=rlocal*8+lane;sums[idx]=sum;barrier(CLK_LOCAL_MEM_FENCE);
    for(int stride=4;stride;stride>>=1){if(lane<stride)sums[idx]+=sums[idx+stride];barrier(CLK_LOCAL_MEM_FENCE);}
    if(lane==0&&row<N)out[(ulong)batch*N+row]=sums[idx];
}
)CLC";
std::atomic<uint64_t> calls{0},q8_calls{0},gpu_ns{0},uploaded{0},cache_hits{0},weight_bytes{0};
std::function<bool()> aborted;
std::string last_error;
struct Core {
    API api;cl_device_id device=nullptr;cl_context context=nullptr;cl_command_queue queue=nullptr;cl_program program=nullptr;cl_kernel mm=nullptr,mv=nullptr;
    std::string name,platform,driver,version;cl_ulong memory=0,max_alloc=0;cl_device_svm_capabilities svm=0;cl_bool unified=0;size_t max_workgroup=0;bool tested=false;float test_error=0;
    std::mutex mutex;
    std::string info(cl_device_info key){size_t length=0;check(api.clGetDeviceInfo(device,key,0,nullptr,&length));std::vector<char> data(length+1);check(api.clGetDeviceInfo(device,key,length,data.data(),nullptr));return data.data();}
    Core(){
        cl_uint count=0;check(api.clGetPlatformIDs(0,nullptr,&count));if(!count)throw std::runtime_error("OPENCL_NO_PLATFORM");
        std::vector<cl_platform_id> platforms(count);check(api.clGetPlatformIDs(count,platforms.data(),nullptr));
        for(auto p:platforms){cl_uint n=0;if(api.clGetDeviceIDs(p,CL_DEVICE_TYPE_GPU,0,nullptr,&n)!=CL_SUCCESS||!n)continue;std::vector<cl_device_id> devices(n);check(api.clGetDeviceIDs(p,CL_DEVICE_TYPE_GPU,n,devices.data(),nullptr));device=devices[0];char text[256]={};check(api.clGetPlatformInfo(p,CL_PLATFORM_NAME,sizeof(text),text,nullptr));platform=text;break;}
        if(!device)throw std::runtime_error("OPENCL_NO_GPU");
        name=info(CL_DEVICE_NAME);driver=info(CL_DRIVER_VERSION);version=info(CL_DEVICE_VERSION);
        if(info(CL_DEVICE_EXTENSIONS).find("cl_khr_fp16")==std::string::npos)throw std::runtime_error("OPENCL_FP16_REQUIRED");
        check(api.clGetDeviceInfo(device,CL_DEVICE_GLOBAL_MEM_SIZE,sizeof(memory),&memory,nullptr));check(api.clGetDeviceInfo(device,CL_DEVICE_MAX_MEM_ALLOC_SIZE,sizeof(max_alloc),&max_alloc,nullptr));
        api.clGetDeviceInfo(device,CL_DEVICE_SVM_CAPABILITIES,sizeof(svm),&svm,nullptr);
        api.clGetDeviceInfo(device,CL_DEVICE_HOST_UNIFIED_MEMORY,sizeof(unified),&unified,nullptr);
        api.clGetDeviceInfo(device,CL_DEVICE_MAX_WORK_GROUP_SIZE,sizeof(max_workgroup),&max_workgroup,nullptr);
        cl_int error=0;context=api.clCreateContext(nullptr,1,&device,nullptr,nullptr,&error);check(error);
        queue=api.clCreateCommandQueue(context,device,CL_QUEUE_PROFILING_ENABLE,&error);check(error);
        program=api.clCreateProgramWithSource(context,1,&source,nullptr,&error);check(error);
        if(api.clBuildProgram(program,1,&device,"-cl-std=CL1.2",nullptr,nullptr)!=CL_SUCCESS)throw std::runtime_error("OPENCL_KERNEL_BUILD_FAILED");
        mm=api.clCreateKernel(program,"cf_mm",&error);check(error);mv=api.clCreateKernel(program,"cf_mv",&error);check(error);
    }
    ~Core(){if(mm)api.clReleaseKernel(mm);if(mv)api.clReleaseKernel(mv);if(program)api.clReleaseProgram(program);if(queue)api.clReleaseCommandQueue(queue);if(context)api.clReleaseContext(context);}
};
Core &core(){static Core instance;return instance;}
struct Mem {
    Core &c;cl_mem value=nullptr;
    Mem(Core &c,cl_mem_flags flags,size_t bytes,void *pointer=nullptr):c(c){if(bytes==0)throw std::runtime_error("OPENCL_EMPTY_BUFFER");if(bytes>c.max_alloc)throw std::runtime_error("OPENCL_ALLOCATION_LIMIT");cl_int error;value=c.api.clCreateBuffer(c.context,flags,bytes,pointer,&error);check(error);}
    ~Mem(){if(value)c.api.clReleaseMemObject(value);}
};
struct Cached {std::unique_ptr<Mem> mem;size_t size;};
struct Stream {
    std::unordered_map<const void*,Cached> weights;
    std::unique_ptr<Mem> input,output;size_t input_size=0,output_size=0;
    cl_mem scratch(Core &c,bool source,size_t bytes){
        auto &mem=source?input:output;auto &size=source?input_size:output_size;
        if(size<bytes){size_t capacity=4096;while(capacity<bytes)capacity*=2;mem=std::make_unique<Mem>(c,source?CL_MEM_READ_ONLY:CL_MEM_WRITE_ONLY,capacity);size=capacity;}
        return mem->value;
    }
};
int kind(enum ggml_type type){return type==GGML_TYPE_Q8_0?0:type==GGML_TYPE_F16?1:2;}
void product(Stream &stream,const ggml_tensor *a,const ggml_tensor *b,ggml_tensor *out){
    if(aborted&&aborted())throw std::runtime_error("CANCELLED");
    Core &c=core();std::lock_guard<std::mutex> guard(c.mutex);
    size_t asize=ggml_nbytes(a),bsize=ggml_nbytes(b),osize=ggml_nbytes(out);cl_mem amem;
    std::unique_ptr<Mem> dynamic;
    ggml_backend_buffer_t buffer=a->view_src?a->view_src->buffer:a->buffer;
    bool immutable=buffer&&ggml_backend_buffer_get_usage(buffer)==GGML_BACKEND_BUFFER_USAGE_WEIGHTS;
    if(immutable){
        auto at=stream.weights.find(a->data);
        if(at!=stream.weights.end()&&at->second.size==asize){amem=at->second.mem->value;cache_hits++;}
        else{auto mem=std::make_unique<Mem>(c,CL_MEM_READ_ONLY|CL_MEM_COPY_HOST_PTR,asize,a->data);amem=mem->value;stream.weights[a->data]={std::move(mem),asize};uploaded+=asize;weight_bytes+=asize;}
    }else{dynamic=std::make_unique<Mem>(c,CL_MEM_READ_ONLY|CL_MEM_COPY_HOST_PTR,asize,a->data);amem=dynamic->value;uploaded+=asize;}
    cl_mem input=stream.scratch(c,true,bsize),output=stream.scratch(c,false,osize);
    check(c.api.clEnqueueWriteBuffer(c.queue,input,CL_FALSE,0,bsize,b->data,0,nullptr,nullptr));uploaded+=bsize;
    cl_kernel kernel=b->ne[1]==1?c.mv:c.mm;cl_uint index=0;
    auto arg=[&](const auto &value){check(c.api.clSetKernelArg(kernel,index++,sizeof(value),&value));};
    arg(amem);arg(input);arg(output);
    cl_int K=a->ne[0],N=a->ne[1],M=b->ne[1],type=kind(a->type);arg(K);arg(N);arg(M);arg(type);
    for(int i=0;i<4;i++){cl_ulong stride=a->nb[i];arg(stride);}for(int i=0;i<4;i++){cl_ulong stride=b->nb[i];arg(stride);}
    cl_int a2=a->ne[2],a3=a->ne[3],b2=b->ne[2],b3=b->ne[3];arg(a2);arg(a3);arg(b2);arg(b3);
    size_t tile=M==1?8:16;size_t global[]={(size_t(N)+tile-1)/tile*tile,M==1?size_t(8):(size_t(M)+15)/16*16,size_t(b2)*b3};size_t local[]={tile,tile,1};
    cl_event event=nullptr;check(c.api.clEnqueueNDRangeKernel(c.queue,kernel,3,nullptr,global,local,0,nullptr,&event));
    cl_int read=c.api.clEnqueueReadBuffer(c.queue,output,CL_TRUE,0,osize,out->data,0,nullptr,nullptr);
    if(read!=CL_SUCCESS){c.api.clReleaseEvent(event);check(read);}
    cl_ulong start=0,end=0;check(c.api.clGetEventProfilingInfo(event,CL_PROFILING_COMMAND_START,sizeof(start),&start,nullptr));check(c.api.clGetEventProfilingInfo(event,CL_PROFILING_COMMAND_END,sizeof(end),&end,nullptr));c.api.clReleaseEvent(event);
    gpu_ns+=end-start;calls++;if(a->type==GGML_TYPE_Q8_0)q8_calls++;
    if(calls.load()%100==0)__android_log_print(ANDROID_LOG_INFO,"CausalityOpenCL","matmul=%llu gpu_ms=%llu weights_mib=%llu",(unsigned long long)calls.load(),(unsigned long long)(gpu_ns.load()/1000000),(unsigned long long)(weight_bytes.load()/1048576));
    if(aborted&&aborted())throw std::runtime_error("CANCELLED");
}
bool supported(ggml_backend_dev_t,const ggml_tensor *op){
    switch(op->op){case GGML_OP_NONE:case GGML_OP_RESHAPE:case GGML_OP_VIEW:case GGML_OP_PERMUTE:case GGML_OP_TRANSPOSE:return true;default:break;}
    if(op->op!=GGML_OP_MUL_MAT||!op->src[0]||!op->src[1]||op->type!=GGML_TYPE_F32||!ggml_is_contiguous(op))return false;
    auto a=op->src[0],b=op->src[1];
    // Dynamic attention views span the full strided KV allocation. Copying that allocation
    // for every token defeats acceleration. Keep those small attention products on CPU;
    // static model projections/FFN/output matrices (the dominant FLOPs) use OpenCL.
    auto buffer=a->view_src?a->view_src->buffer:a->buffer;
    if(a->type!=GGML_TYPE_Q8_0&&(!buffer||ggml_backend_buffer_get_usage(buffer)!=GGML_BACKEND_BUFFER_USAGE_WEIGHTS))return false;
    return (a->type==GGML_TYPE_Q8_0||a->type==GGML_TYPE_F16||a->type==GGML_TYPE_F32)&&b->type==GGML_TYPE_F32&&a->ne[0]==b->ne[0]&&b->ne[2]%a->ne[2]==0&&b->ne[3]%a->ne[3]==0;
}
bool host(ggml_backend_dev_t,ggml_backend_buffer_type_t buft){return ggml_backend_buft_is_host(buft);}
bool offload(ggml_backend_dev_t dev,const ggml_tensor *op){return op->op==GGML_OP_MUL_MAT&&supported(dev,op);}
const char *name(ggml_backend_dev_t){return "OpenCLMali";}
const char *description(ggml_backend_dev_t){return core().name.c_str();}
enum ggml_backend_dev_type type(ggml_backend_dev_t){return GGML_BACKEND_DEVICE_TYPE_ACCEL;}
void memory(ggml_backend_dev_t,size_t *free,size_t *total){*total=core().memory;*free=*total>weight_bytes?*total-weight_bytes:0;}
ggml_backend_buffer_type_t buft(ggml_backend_dev_t){return ggml_backend_cpu_buffer_type();}
ggml_backend_buffer_t from_host(ggml_backend_dev_t,void *ptr,size_t size,size_t){return ggml_backend_cpu_buffer_from_ptr(ptr,size);}
void props(ggml_backend_dev_t dev,ggml_backend_dev_props *p){memset(p,0,sizeof(*p));p->name=name(dev);p->description=description(dev);p->type=type(dev);memory(dev,&p->memory_free,&p->memory_total);p->caps.buffer_from_host_ptr=true;p->caps.mmap_support=true;}
const char *stream_name(ggml_backend_t){return "OpenCLMali";}
void stream_free(ggml_backend_t b){delete static_cast<Stream*>(b->context);delete b;}
ggml_status compute(ggml_backend_t backend,ggml_cgraph *graph){
    try{for(int i=0;i<ggml_graph_n_nodes(graph);i++){auto node=ggml_graph_node(graph,i);if((node->flags&GGML_TENSOR_FLAG_COMPUTE)==0||ggml_is_empty(node))continue;if(node->op==GGML_OP_MUL_MAT)product(*static_cast<Stream*>(backend->context),node->src[0],node->src[1],node);else if(!supported(backend->device,node))throw std::runtime_error(std::string("OPENCL_UNSUPPORTED_")+ggml_op_name(node->op));}return GGML_STATUS_SUCCESS;}
    catch(const std::exception &error){last_error=error.what();__android_log_print(ANDROID_LOG_ERROR,"CausalityOpenCL","%s",last_error.c_str());return GGML_STATUS_FAILED;}
    catch(...){last_error="OPENCL_COMPUTE_FAILED";return GGML_STATUS_FAILED;} // Never replace failed OpenCL work with CPU computation.
}
ggml_backend_t init(ggml_backend_dev_t dev,const char*){
    ggml_backend_i iface={};iface.get_name=stream_name;iface.free=stream_free;iface.graph_compute=compute;
    static ggml_guid guid={0x43,0x46,0x4d,0x41,0x4c,0x49,0x4f,0x43,0x4c,0x30,0x30,0x30,0x30,0x30,0x30,0x31};
    return new ggml_backend{&guid,iface,dev,new Stream};
}
ggml_backend_device_i dev_iface(){ggml_backend_device_i i={};i.get_name=name;i.get_description=description;i.get_type=type;i.get_memory=memory;i.get_props=props;i.init_backend=init;i.get_buffer_type=buft;i.buffer_from_host_ptr=from_host;i.supports_op=supported;i.supports_buft=host;i.offload_op=offload;return i;}
size_t count(ggml_backend_reg_t){return 1;}
ggml_backend_dev_t device(ggml_backend_reg_t reg,size_t index){if(index)throw std::runtime_error("OPENCL_DEVICE_INDEX");static ggml_backend_device dev={dev_iface(),reg,nullptr};return &dev;}
const char *reg_name(ggml_backend_reg_t){return "CausalityMaliOpenCL";}
std::string quote(const std::string &s){std::string out="\"";for(char c:s){if(c=='"'||c=='\\')out+='\\';if(static_cast<unsigned char>(c)>=32)out+=c;}return out+'"';}
}
void cf_opencl_register(std::function<bool()> cancel){
    aborted=std::move(cancel);core();static bool registered=false;
    if(!registered){static ggml_backend_reg reg={GGML_BACKEND_API_VERSION,{reg_name,count,device,nullptr},nullptr};ggml_backend_register(&reg);registered=true;}
}
std::string cf_opencl_stats(){
    return "{\"engine\":\"OpenCL\",\"gpu_matmul_calls\":"+std::to_string(calls.load())+",\"gpu_q8_matmul_calls\":"+std::to_string(q8_calls.load())+",\"gpu_kernel_time_ns\":"+std::to_string(gpu_ns.load())+",\"gpu_uploaded_bytes\":"+std::to_string(uploaded.load())+",\"gpu_weight_cache_hits\":"+std::to_string(cache_hits.load())+",\"gpu_cached_weight_bytes\":"+std::to_string(weight_bytes.load())+"}";
}
void cf_opencl_reset_stats(){calls=0;q8_calls=0;gpu_ns=0;uploaded=0;cache_hits=0;weight_bytes=0;}
std::string cf_opencl_probe(){
    Core &c=core();
    if(!c.tested){
        int cases=0;
        for(ggml_type dtype:{GGML_TYPE_Q8_0,GGML_TYPE_F16,GGML_TYPE_F32})for(int tokens:{1,11})for(int batches:{1,3}){
            Stream stream;const int K=64,N=13;const bool padded=batches>1;
            const size_t astep=dtype==GGML_TYPE_Q8_0?34:dtype==GGML_TYPE_F16?2:padded?8:4;
            const size_t packed=dtype==GGML_TYPE_Q8_0?68:(K-1)*astep+ggml_type_size(dtype);
            const size_t rowbytes=packed+(padded?16:0),bstep=padded?2:1,brow=K*bstep+(padded?8:0),bplane=brow*tokens+(padded?16:0);
            std::vector<unsigned char> wa(rowbytes*N);std::vector<float> wb(bplane*batches),actual(N*tokens*batches);
            for(int r=0;r<N;r++)for(int k=0;k<K;k++){
                float value=float((r*7+k*3)%17-8)*.125f;
                if(dtype==GGML_TYPE_Q8_0){ggml_fp16_t d=ggml_fp32_to_fp16(.125f);memcpy(wa.data()+r*rowbytes+(k/32)*34,&d,2);wa[r*rowbytes+(k/32)*34+2+k%32]=static_cast<int8_t>((r*7+k*3)%17-8);}
                else if(dtype==GGML_TYPE_F16){auto v=ggml_fp32_to_fp16(value);memcpy(wa.data()+r*rowbytes+k*astep,&v,2);}
                else memcpy(wa.data()+r*rowbytes+k*astep,&value,4);
            }
            for(int batch=0;batch<batches;batch++)for(int m=0;m<tokens;m++)for(int k=0;k<K;k++)wb[batch*bplane+m*brow+k*bstep]=float((batch*7+m*13+k)%23-11)*.0617f;
            ggml_tensor a={},b={},o={};a.type=dtype;b.type=o.type=GGML_TYPE_F32;a.data=wa.data();b.data=wb.data();o.data=actual.data();
            a.ne[0]=b.ne[0]=K;a.ne[1]=o.ne[0]=N;b.ne[1]=o.ne[1]=tokens;
            a.ne[2]=a.ne[3]=b.ne[3]=o.ne[3]=1;b.ne[2]=o.ne[2]=batches;
            a.nb[0]=astep;a.nb[1]=rowbytes;a.nb[2]=a.nb[3]=rowbytes*N;
            b.nb[0]=bstep*4;b.nb[1]=brow*4;b.nb[2]=bplane*4;b.nb[3]=bplane*batches*4;
            o.nb[0]=4;o.nb[1]=N*4;o.nb[2]=N*tokens*4;o.nb[3]=N*tokens*batches*4;
            auto weights=ggml_backend_buft_alloc_buffer(ggml_backend_cpu_buffer_type(),wa.size());memcpy(ggml_backend_buffer_get_base(weights),wa.data(),wa.size());a.data=ggml_backend_buffer_get_base(weights);ggml_backend_buffer_set_usage(weights,GGML_BACKEND_BUFFER_USAGE_WEIGHTS);a.buffer=weights;
            try{
                for(int repeat=0;repeat<2;repeat++){
                    product(stream,&a,&b,&o);
                    for(int batch=0;batch<batches;batch++)for(int m=0;m<tokens;m++)for(int r=0;r<N;r++){
                        float expected=0;for(int k=0;k<K;k++)expected+=float((r*7+k*3)%17-8)*.125f*wb[batch*bplane+m*brow+k*bstep];
                        float error=std::abs(expected-actual[(batch*tokens+m)*N+r]);c.test_error=std::max(c.test_error,error);if(!std::isfinite(error)||error>0.002f)throw std::runtime_error("OPENCL_SELF_TEST_FAILED");
                    }
                    cases++;
                }
            }catch(...){ggml_backend_buffer_free(weights);throw;}
            ggml_backend_buffer_free(weights);
        }
        if(cases!=24||cache_hits.load()<12)throw std::runtime_error("OPENCL_CACHE_TEST_FAILED");
        // Match ggml's graph contract: unused/empty nodes must never allocate zero-sized CL buffers.
        auto gc=ggml_init({ggml_graph_overhead_custom(4,false)+4096,nullptr,true});
        if(!gc)throw std::runtime_error("OPENCL_GRAPH_TEST_FAILED");
        auto graph=ggml_new_graph_custom(gc,4,false);ggml_tensor empty={};empty.type=GGML_TYPE_F32;empty.op=GGML_OP_MUL_MAT;empty.ne[0]=64;empty.ne[1]=0;empty.ne[2]=empty.ne[3]=1;empty.flags=GGML_TENSOR_FLAG_COMPUTE;
        ggml_build_forward_expand(graph,&empty);auto backend=init(device(nullptr,0),nullptr);auto before=calls.load();
        auto status=compute(backend,graph);stream_free(backend);ggml_free(gc);
        if(status!=GGML_STATUS_SUCCESS||calls.load()!=before)throw std::runtime_error("OPENCL_GRAPH_TEST_FAILED");
        c.tested=true;cf_opencl_reset_stats();
    }
    return "{\"engine\":\"OpenCL\",\"platform\":"+quote(c.platform)+",\"device\":"+quote(c.name)+",\"driver\":"+quote(c.driver)+",\"version\":"+quote(c.version)+",\"svm_capabilities\":"+std::to_string(c.svm)+",\"unified_memory\":"+(c.unified?"true":"false")+",\"max_workgroup_size\":"+std::to_string(c.max_workgroup)+",\"global_memory_bytes\":"+std::to_string(c.memory)+",\"max_allocation_bytes\":"+std::to_string(c.max_alloc)+",\"matrix_self_test\":true,\"matrix_test_cases\":24,\"strided_and_batched_tests\":true,\"weight_cache_test\":true,\"empty_graph_test\":true,\"max_absolute_error\":"+std::to_string(c.test_error)+"}";
}

std::string cf_opencl_last_error(){return last_error;}
uint64_t cf_opencl_matmul_count(){return calls.load();}

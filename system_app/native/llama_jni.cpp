#include <jni.h>
#include <llama.h>
#include "mali_opencl.h"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <string>
#include <vector>
#include <stdexcept>
#include <unistd.h>

namespace {
std::atomic<bool> cancelled{false};
std::atomic<int> loads{0},prompt_tokens{0},generated_tokens{0};
std::atomic<uint64_t> inference_gpu_calls{0};
std::atomic<bool> cache_hit{false};
std::chrono::steady_clock::time_point deadline;
llama_model *model=nullptr;
llama_context *context=nullptr;
FILE *model_file=nullptr;
std::string identity;
bool abort_eval(void *) { return cancelled.load() || std::chrono::steady_clock::now()>=deadline; }
bool progress(float,void *) { return !abort_eval(nullptr); }
void silent_log(ggml_log_level,const char *,void *) {}
void fail(JNIEnv *env,const char *code) { env->ThrowNew(env->FindClass("java/io/IOException"),code); }
std::string string(JNIEnv *env,jstring s) {
    // Java passes UTF-8 bytes through byte[] for prompts, avoiding JNI modified UTF-8.
    const char *v=env->GetStringUTFChars(s,nullptr);std::string result(v);env->ReleaseStringUTFChars(s,v);return result;
}
std::string bytes(JNIEnv *env,jbyteArray a) {
    std::string result(env->GetArrayLength(a),'\0');env->GetByteArrayRegion(a,0,result.size(),reinterpret_cast<jbyte*>(result.data()));return result;
}
void release() {
    if(context)llama_free(context);context=nullptr;
    if(model)llama_model_free(model);model=nullptr;
    if(model_file)fclose(model_file);model_file=nullptr;identity.clear();cf_opencl_reset_stats();
}
void decode(llama_batch_ext *batch,const llama_token *tokens,int count,int pos) {
    llama_batch_ext_clear(batch);
    for(int i=0;i<count;i++) {int at=llama_batch_ext_add_token(batch,0,tokens[i]);llama_pos p=pos+i;llama_batch_ext_set_pos(batch,at,&p);}
    llama_batch_ext_set_output_logits(batch,count-1,true);
    if(abort_eval(nullptr))throw std::runtime_error(cancelled?"CANCELLED":"DEADLINE_EXCEEDED");
    if(llama_process(context,LLAMA_PROCESS_TYPE_DECODE,batch)!=0)throw std::runtime_error(abort_eval(nullptr)?(cancelled?"CANCELLED":"DEADLINE_EXCEEDED"):(cf_opencl_last_error().empty()?"INFERENCE_FAILED":cf_opencl_last_error()));
}
}
extern "C" JNIEXPORT void JNICALL Java_com_causalityflinger_agent_LlamaNative_cancel(JNIEnv*,jclass) {cancelled=true;}
extern "C" JNIEXPORT void JNICALL Java_com_causalityflinger_agent_LlamaNative_resetCancel(JNIEnv*,jclass) {cancelled=false;}
extern "C" JNIEXPORT void JNICALL Java_com_causalityflinger_agent_LlamaNative_unload(JNIEnv*,jclass) {release();}
extern "C" JNIEXPORT jstring JNICALL Java_com_causalityflinger_agent_LlamaNative_stats(JNIEnv *env,jclass) {
    std::string json="{\"model_load_count\":"+std::to_string(loads.load())+",\"model_cache_hit\":"+(cache_hit?"true":"false")+",\"prompt_tokens\":"+std::to_string(prompt_tokens.load())+",\"generated_tokens\":"+std::to_string(generated_tokens.load())+"}";
    json.pop_back();json+=",\"gpu_matmul_calls_this_inference\":"+std::to_string(inference_gpu_calls.load())+",\"compute\":"+cf_opencl_stats()+"}";
    return env->NewStringUTF(json.c_str());
}
extern "C" JNIEXPORT jbyteArray JNICALL Java_com_causalityflinger_agent_LlamaNative_infer(JNIEnv *env,jclass,jint fd,jstring id,jbyteArray system_text,jbyteArray user_text,jbyteArray grammar_text,jint timeout_ms) {
    llama_sampler *sampler=nullptr;llama_batch_ext *batch=nullptr;
    try {
        deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(timeout_ms);
        const std::string selected=string(env,id),system=bytes(env,system_text),user=bytes(env,user_text),grammar=bytes(env,grammar_text);
        cache_hit=model&&identity==selected;generated_tokens=0;inference_gpu_calls=0;
        if(!model||identity!=selected) {
            release();llama_log_set(silent_log,nullptr);cf_opencl_register([] {return abort_eval(nullptr);});cf_opencl_probe();llama_backend_init();
            int copy=dup(fd);if(copy<0)throw std::runtime_error("MODEL_UNAVAILABLE");
            model_file=fdopen(copy,"rb");if(!model_file){close(copy);throw std::runtime_error("MODEL_UNAVAILABLE");}
            auto params=llama_model_default_params();params.n_gpu_layers=0;params.load_mode=LLAMA_LOAD_MODE_MMAP;params.use_extra_bufts=false;
            params.progress_callback=progress;params.progress_callback_user_data=nullptr;
            model=llama_model_load_from_file_ptr(model_file,params);if(!model)throw std::runtime_error(abort_eval(nullptr)?"CANCELLED":"MODEL_INVALID");
            auto cp=llama_context_default_params();cp.n_ctx=4096;cp.n_batch=256;cp.n_ubatch=128;cp.n_threads=4;cp.n_threads_batch=4;cp.op_offload=true;cp.abort_callback=abort_eval;cp.abort_callback_data=nullptr;
            context=llama_init_from_model(model,cp);if(!context)throw std::runtime_error("RESOURCE_EXHAUSTED");identity=selected;loads++;
        }
        const llama_vocab *vocab=llama_model_get_vocab(model);
        const char *tmpl=llama_model_chat_template(model,nullptr);if(!tmpl)throw std::runtime_error("CHAT_TEMPLATE_UNSUPPORTED");
        llama_chat_message messages[]={{"system",system.c_str()},{"user",user.c_str()}};
        int size=llama_chat_apply_template(tmpl,messages,2,true,nullptr,0);if(size<0||size>50000)throw std::runtime_error("CHAT_TEMPLATE_UNSUPPORTED");
        std::vector<char> formatted(size+1);int actual=llama_chat_apply_template(tmpl,messages,2,true,formatted.data(),formatted.size());
        if(actual<0||actual>size)throw std::runtime_error("CHAT_TEMPLATE_UNSUPPORTED");
        std::string prompt(formatted.data(),actual);
        // Qwen3's documented non-thinking assistant prefix. Other templates retain their own format.
        if(prompt.find("<|im_start|>assistant\n")!=std::string::npos && std::string(tmpl).find("enable_thinking")!=std::string::npos)prompt+="<think>\n\n</think>\n\n";
        int count=-llama_tokenize(vocab,prompt.data(),prompt.size(),nullptr,0,true,true);
        if(count<1||count+160>4096)throw std::runtime_error("CONTEXT_EXCEEDED");
        prompt_tokens=count;
        std::vector<llama_token> tokens(count);if(llama_tokenize(vocab,prompt.data(),prompt.size(),tokens.data(),count,true,true)!=count)throw std::runtime_error("TOKENIZATION_FAILED");
        uint64_t gpu_start=cf_opencl_matmul_count();
        llama_memory_clear(llama_get_memory(context),true);
        sampler=llama_sampler_chain_init(llama_sampler_chain_default_params());
        auto constrained=llama_sampler_init_grammar(vocab,grammar.c_str(),"root");if(!constrained)throw std::runtime_error("INVALID_GRAMMAR");
        llama_sampler_chain_add(sampler,constrained);llama_sampler_chain_add(sampler,llama_sampler_init_greedy());
        batch=llama_batch_ext_init(context);
        for(int offset=0;offset<count;offset+=256)decode(batch,tokens.data()+offset,std::min(256,count-offset),offset);
        std::string result;bool complete=false;
        for(int i=0;i<160;i++) {
            if(abort_eval(nullptr))throw std::runtime_error(cancelled?"CANCELLED":"DEADLINE_EXCEEDED");
            llama_token token=llama_sampler_sample(sampler,context,-1);
            if(llama_vocab_is_eog(vocab,token)){complete=true;break;}
            generated_tokens++;
            char piece[512];int n=llama_token_to_piece(vocab,token,piece,sizeof(piece),0,false);
            if(n<0||result.size()+n>4096)throw std::runtime_error("OUTPUT_EXCEEDED");result.append(piece,n);
            // Grammar permits exactly one closed JSON object. No prose or additional input is executed.
            if(result.find('}')!=std::string::npos){complete=true;break;}
            decode(batch,&token,1,count+i);
        }
        if(!complete)throw std::runtime_error("OUTPUT_EXCEEDED");
        inference_gpu_calls=cf_opencl_matmul_count()-gpu_start;
        if(inference_gpu_calls==0)throw std::runtime_error("OPENCL_NOT_USED");
        llama_batch_ext_free(batch);llama_sampler_free(sampler);
        auto output=env->NewByteArray(result.size());env->SetByteArrayRegion(output,0,result.size(),reinterpret_cast<const jbyte*>(result.data()));return output;
    }catch(const std::bad_alloc&){if(batch)llama_batch_ext_free(batch);if(sampler)llama_sampler_free(sampler);release();fail(env,"RESOURCE_EXHAUSTED");}
    catch(const std::exception&error){if(batch)llama_batch_ext_free(batch);if(sampler)llama_sampler_free(sampler);release();fail(env,error.what());}
    return nullptr;
}

extern "C" JNIEXPORT jstring JNICALL Java_com_causalityflinger_agent_LlamaNative_openclProbe(JNIEnv *env,jclass) {
    try{cf_opencl_register([]{return false;});auto result=cf_opencl_probe();return env->NewStringUTF(result.c_str());}
    catch(const std::exception& error){fail(env,error.what());return nullptr;}
}

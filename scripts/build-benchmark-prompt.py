#!/usr/bin/env python3
"""Compile the production prompt/parser and AOSP JSON on a host JVM; no Android code changes."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib,json,pathlib,re,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    build=ROOT/'benchmarks/runtime/prompt';source=build/'src';classes=build/'classes';classes.mkdir(parents=True,exist_ok=True)
    def put(rel,text):
        p=source/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);return p
    generated=[]
    for name in ('UiObservation','UiElement','ForegroundState','ActionRequest'):
        aidl=ROOT/f'automation_bridge/api/com/causalityflinger/bridge/api/{name}.aidl'
        fields=[]
        for line in aidl.read_text().splitlines():
            match=re.fullmatch(r'\s*(String\[\]|String|int|long|float|boolean|ForegroundState|UiElement\[\])\s+(\w+)(\s*=\s*[^;]+)?;\s*',line)
            if match:fields.append('public '+match[1]+' '+match[2]+(match[3] or '')+';')
        generated.append(put(f'com/causalityflinger/bridge/api/{name}.java','package com.causalityflinger.bridge.api; public class '+name+' {'+'\n'.join(fields)+'}\n'))
    generated.append(put('android/annotation/SystemApi.java','package android.annotation; public @interface SystemApi { Client client(); enum Client { MODULE_LIBRARIES } }'))
    generated.append(put('android/compat/annotation/UnsupportedAppUsage.java','package android.compat.annotation; public @interface UnsupportedAppUsage {}'))
    for name in ('NonNull','Nullable'):
        generated.append(put(f'libcore/util/{name}.java','package libcore.util; import java.lang.annotation.*; @Target({ElementType.TYPE_USE,ElementType.METHOD,ElementType.PARAMETER,ElementType.FIELD}) public @interface '+name+' {}'))
    production=[ROOT/f'system_app/src/com/causalityflinger/agent/{name}.java' for name in ('LocalPrompt','StepDecision','ScrollAction','AgentObservation','core/AgentCore')]
    json_sources=sorted((ROOT/'aosp/android-15.0.0_r1/libcore/json/src/main/java/org/json').glob('*.java'))
    harness=ROOT/'benchmarks/java/com/causalityflinger/agent/BenchmarkPrompt.java'
    sources=generated+production+json_sources+[harness]
    subprocess.run(['javac','-encoding','UTF-8','-d',str(classes),*map(str,sources)],check=True)
    (build/'provenance.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in production+json_sources+[harness]},indent=2)+'\n')
    print('Built unmodified production LocalPrompt/StepDecision/ScrollAction with AOSP JSON; parcel DTOs are host-only field holders.')
if __name__=='__main__':main()

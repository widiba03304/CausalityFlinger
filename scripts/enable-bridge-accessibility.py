#!/usr/bin/env python3
"""Enable the Bridge's declared accessibility service on the dedicated development AVD."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import subprocess
ADB=['docker','exec','causality-aosp-trace','adb','-s','emulator-5556']
COMPONENT='com.causalityflinger.bridge/com.causalityflinger.bridge.BridgeAccessibilityService'
def main():
    previous=subprocess.check_output(ADB+['shell','settings','get','secure','enabled_accessibility_services']).decode().strip()
    entries=[] if previous in ('','null') else previous.split(':')
    aliases=[COMPONENT,'com.causalityflinger.bridge/.BridgeAccessibilityService']
    state=subprocess.check_output(ADB+['shell','dumpsys','accessibility']).decode()
    crashed=next((line for line in state.splitlines() if 'Crashed services:' in line),'')
    if any(value in crashed for value in aliases):
        keep=[value for value in entries if value not in aliases]
        if keep:subprocess.check_call(ADB+['shell','settings','put','secure','enabled_accessibility_services',':'.join(keep)])
        else:subprocess.check_call(ADB+['shell','settings','delete','secure','enabled_accessibility_services'])
        entries=keep
    if not any(value in entries for value in aliases):
        entries.append(COMPONENT);subprocess.check_call(ADB+['shell','settings','put','secure','enabled_accessibility_services',':'.join(entries)])
    subprocess.check_call(ADB+['shell','settings','put','secure','accessibility_enabled','1'])
    print('Bridge accessibility enabled; existing service entries preserved.')
if __name__=='__main__':main()

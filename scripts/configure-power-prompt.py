#!/usr/bin/env python3
"""Configure the Agent power-key target on the dedicated development AVD."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ADB=['docker','exec','causality-aosp-trace','adb','-s','emulator-5556']
def adb(*args):return subprocess.check_output(ADB+list(args),text=True)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--restart-framework',action='store_true');args=parser.parse_args()
    print(adb('install','--no-incremental','-r','/workspaces/CausalityFlinger/system_app/build/sdk/CausalityAgentPowerEntry.apk').strip())
    print(adb('install','--no-incremental','-r','/workspaces/CausalityFlinger/system_app/build/sdk/CausalityAgentPowerShortcut.apk').strip())
    adb('shell','cmd','overlay','enable','--user','0','com.causalityflinger.agent.power')
    adb('shell','settings','delete','global','power_button_double_press')
    adb('shell','settings','put','secure','camera_double_tap_power_gesture_disabled','0')
    adb('shell','pm','grant','com.causalityflinger.agent','android.permission.POST_NOTIFICATIONS')
    adb('shell','appops','set','com.causalityflinger.agent','SYSTEM_ALERT_WINDOW','allow')
    if args.restart_framework:adb('shell','setprop','ctl.restart','zygote')
    print('SystemUI double-power gesture configured for the Agent overlay modal. Camera and emergency gesture detection remain in AOSP.')
if __name__=='__main__':main()

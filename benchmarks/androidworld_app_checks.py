"""Finish and verify the two onboarding flows affected by API33 image revision 17."""

import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/"scripts"))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import re
import time

from android_world.env import adb_utils, representation_utils
from android_world.utils import app_snapshot


def check_bootstrap_apps(env):
    package = 'com.google.androidenv.accessibilityforwarder'
    # UIAutomation suppresses accessibility services; the upstream forwarder's
    # polling thread can crash when its service context is detached. Keep that
    # app stopped during setup-only UI dumps, then let the normal loader restore
    # its official service after bootstrap.
    adb_utils.check_ok(adb_utils.issue_generic_request(['shell', 'pm', 'disable-user', '--user', '0', package], env.controller))
    try:
        return _check_bootstrap_apps(env)
    finally:
        adb_utils.check_ok(adb_utils.issue_generic_request(['shell', 'pm', 'enable', '--user', '0', package], env.controller))
        adb_utils.check_ok(adb_utils.issue_generic_request(['shell', 'am', 'force-stop', package], env.controller))


def _check_bootstrap_apps(env):
    report = {}
    def elements_now():
        # Bootstrap permission activities can outlive their parent activity.
        # Use a synchronous UI dump here; the benchmark smoke below still
        # exercises the official accessibility forwarder and JSONAction path.
        return representation_utils.xml_dump_to_ui_elements(adb_utils.uiautomator_dump(env.controller))

    for app in ('contacts', 'open tracks'):
        adb_utils.launch_app(app, env.controller)
        time.sleep(2)
        dismissed = []
        for _ in range(4):
            elements = elements_now()
            target = None
            for element in elements:
                text = (element.text or '').replace('’', "'").casefold()
                wanted = ('skip', "don't allow") if app == 'contacts' else ('allow',)
                if text in wanted and element.is_clickable:
                    target = element
                    dismissed.append(element.text)
                    break
            if target is None:
                break
            x, y = target.bbox_pixels.center
            adb_utils.check_ok(adb_utils.tap_screen(int(x), int(y), env.controller))
            time.sleep(1)
        # Check a fresh launch after the permission activity has finished.
        adb_utils.launch_app(app, env.controller)
        time.sleep(2)
        elements = elements_now()
        labels = {value for e in elements for value in (e.text, e.content_description) if value}
        if app == 'contacts':
            if not labels.intersection({'Create contact', 'Search contacts', 'Fix & manage'}):
                raise RuntimeError('Contacts is still blocked by onboarding: ' + str(sorted(labels)))
        elif 'Record' not in labels:
            raise RuntimeError('OpenTracks recording screen is unavailable: ' + str(sorted(labels)))
        adb_utils.close_app(app, env.controller)
        app_snapshot.save_snapshot(app, env.controller)
        report[app] = {'status': 'passed', 'dismissed': dismissed, 'visible_labels': sorted(labels), 'snapshot_saved': True}

    # The official setup expects a Bluetooth permission dialog even when the
    # image has already granted it. Verify the permission state independently.
    result = adb_utils.issue_generic_request(
        ['shell', 'dumpsys', 'package', 'de.dennisguse.opentracks'], env.controller)
    output = result.generic.output.decode() if isinstance(result.generic.output, bytes) else result.generic.output
    permissions = ('BLUETOOTH_SCAN', 'BLUETOOTH_CONNECT', 'ACCESS_FINE_LOCATION', 'ACCESS_COARSE_LOCATION', 'POST_NOTIFICATIONS')
    granted = {p: bool(re.search(r'android\.permission\.' + p + r': granted=true', output)) for p in permissions}
    report['open tracks']['permissions'] = granted
    if not all(granted.values()):
        raise RuntimeError('OpenTracks permissions incomplete: ' + str(granted))
    return report

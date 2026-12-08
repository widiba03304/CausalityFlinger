# Architecture-independent settings app for emulator and Pixel products.
PRODUCT_PACKAGES += CausalityAgent
PRODUCT_PACKAGES += CausalityInference
PRODUCT_PACKAGES += causality-agent-privapp-permissions
PRODUCT_PACKAGES += CausalityAutomationBridge
PRODUCT_PACKAGES += CausalityAgentPowerShortcut
PRODUCT_PACKAGES += CausalityAgentPowerEntry

# Optional local development host key. The GSI adbd auth patch reads this
# root-owned system file; authentication remains enabled for all other hosts.
ifneq (,$(filter eng userdebug,$(TARGET_BUILD_VARIANT)))
ifneq (,$(wildcard packages/apps/CausalityAgent/local/usb-host-adbkey.pub))
ifeq ($(USE_SOONG_DEFINED_SYSTEM_IMAGE),true)
PRODUCT_PACKAGES += causality_adb_keys
else
PRODUCT_COPY_FILES += \
    packages/apps/CausalityAgent/local/usb-host-adbkey.pub:$(TARGET_COPY_OUT_SYSTEM)/etc/causality_adb_keys
endif
PRODUCT_ARTIFACT_PATH_REQUIREMENT_ALLOWED_LIST += system/etc/causality_adb_keys
endif
endif

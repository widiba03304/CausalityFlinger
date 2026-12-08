package com.causalityflinger.bridge.api;
parcelable UiElement {
    String elementId;
    String parentId;
    String packageName;
    String className;
    String text;
    String contentDescription;
    String resourceId;
    int left;
    int top;
    int right;
    int bottom;
    boolean visible;
    boolean enabled;
    boolean clickable;
    boolean longClickable;
    boolean editable;
    boolean scrollable;
    boolean selected;
    boolean checked;
    boolean password;
    String[] actions;
    boolean checkable;
    String hint;
}

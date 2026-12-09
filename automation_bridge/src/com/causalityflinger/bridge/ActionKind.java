package com.causalityflinger.bridge;

import android.view.KeyEvent;
import com.causalityflinger.bridge.api.ActionRequest;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

/** Supported ActionRequest.type values and how they map to input shapes. */
enum ActionKind {
  TAP,
  LONG_PRESS,
  SWIPE,
  KEY,
  BACK,
  CLICK_ELEMENT;

  enum Shape {
    POINTER_HOLD,
    POINTER_SWIPE,
    KEY_STROKE
  }

  static final Set<String> NAMES =
      Collections.unmodifiableSet(
          new HashSet<>(
              Arrays.asList("TAP", "LONG_PRESS", "SWIPE", "KEY", "BACK", "CLICK_ELEMENT")));

  static final Set<Integer> KEY_CODES =
      Collections.unmodifiableSet(
          new HashSet<>(Arrays.asList(4, 19, 20, 21, 22, 23, 61, 66, 67, 111, 112, 122, 123)));

  static ActionKind from(String type) {
    if (type == null) {
      return null;
    }
    try {
      return valueOf(type);
    } catch (IllegalArgumentException ignored) {
      return null;
    }
  }

  Shape shape() {
    switch (this) {
      case SWIPE:
        return Shape.POINTER_SWIPE;
      case KEY:
      case BACK:
        return Shape.KEY_STROKE;
      case TAP:
      case LONG_PRESS:
      case CLICK_ELEMENT:
      default:
        return Shape.POINTER_HOLD;
    }
  }

  boolean isKey() {
    return shape() == Shape.KEY_STROKE;
  }

  boolean needsPreview() {
    return !isKey();
  }

  int keyCode(ActionRequest r) {
    return this == BACK ? KeyEvent.KEYCODE_BACK : r.keyCode;
  }
}

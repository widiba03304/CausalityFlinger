"""Compile the production helpers against host mocks; no Android device needed."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GuiTraceHelpers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def write(self, name, text):
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))
        return path

    def run_checked(self, *args):
        result = subprocess.run(args, cwd=self.path, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_native_enable_disable_results_and_exception_exit(self):
        self.assertIsNotNone(shutil.which('g++'))
        self.write('android/log.h', '''
            #pragma once
            #define ANDROID_LOG_INFO 4
            int __android_log_print(int, const char*, const char*, ...);
        ''')
        self.write('sys/system_properties.h', '''
            #pragma once
            #define PROP_VALUE_MAX 92
            int __system_property_get(const char*, char*);
        ''')
        self.write('test.cpp', r'''
            #include <cassert>
            #include <cstdarg>
            #include <cstdio>
            #include <cstring>
            #include <stdexcept>
            #include <string>
            #include <vector>
            #include "CausalityGuiTrace.h"
            #ifdef LOG_TAG
            #error "The probe helper must not define or alter the caller's LOG_TAG"
            #endif
            std::vector<std::string> logs;
            const char* level = "";
            int __system_property_get(const char*, char* out) {
                std::strcpy(out, level); return std::strlen(level);
            }
            int __android_log_print(int, const char*, const char* format, ...) {
                char message[2048]; va_list args; va_start(args, format);
                int size = std::vsnprintf(message, sizeof(message), format, args);
                va_end(args); logs.emplace_back(message); return size;
            }
            using android::causality::GuiTraceScope;
            void throwing() {
                GuiTraceScope scope("test", "throw", "event", 11);
                throw std::runtime_error("expected");
            }
            int main() {
                { GuiTraceScope scope("test", "off", "event"); scope.note("x=%d", 1); }
                assert(logs.empty());
                level = "D";
                { GuiTraceScope scope("test", "normal", "event", 7, 8);
                  scope.output(9); scope.result(42); scope.note("field=%d", 3); }
                assert(logs.size() == 3);
                assert(logs[0].find("phase=IN") != std::string::npos);
                assert(logs[1].find("phase=DATA") != std::string::npos);
                assert(logs[2].find("phase=OUT") != std::string::npos);
                assert(logs[2].find("out_known=1 out_id=9") != std::string::npos);
                assert(logs[2].find("result_known=1 result=42") != std::string::npos);
                try { throwing(); } catch (const std::runtime_error&) {}
                assert(logs.size() == 5);
                assert(logs.back().find("op=throw phase=OUT") != std::string::npos);
                level = "S";
                { GuiTraceScope scope("test", "off", "event"); }
                assert(logs.size() == 5);
            }
        ''')
        self.run_checked('g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-D__ANDROID__',
                         '-I' + str(self.path), '-I' + str(ROOT/'instrumentation/native'),
                         'test.cpp', '-o', 'test')
        self.run_checked(str(self.path/'test'))

    def test_java_noop_results_and_exception_exit(self):
        self.assertIsNotNone(shutil.which('javac'))
        self.write('android/util/CausalityGuiTrace.java',
                   (ROOT/'instrumentation/java/CausalityGuiTrace.java').read_text())
        self.write('android/util/Log.java', '''
            package android.util;
            public final class Log {
                public static final int DEBUG=3;
                public static boolean enabled=false;
                public static java.util.List<String> messages=new java.util.ArrayList<>();
                public static boolean isLoggable(String tag, int level) {return enabled;}
                public static int i(String tag, String text) {messages.add(text); return 0;}
            }
        ''')
        self.write('android/os/Process.java', '''
            package android.os;
            public final class Process {
                public static int myPid() {return 1;}
                public static int myTid() {return 2;}
            }
        ''')
        self.write('Test.java', '''
            import android.util.CausalityGuiTrace;
            import android.util.Log;
            public class Test {
                public static void main(String[] args) {
                    var off=CausalityGuiTrace.begin("test","off","event",1,0);
                    assert off==CausalityGuiTrace.begin("test","off","event",2,0);
                    off.result(99); off.output(99); off.note("ignored"); off.close();
                    assert Log.messages.isEmpty();
                    Log.enabled=true;
                    try (var scope=CausalityGuiTrace.begin("test","normal","event",7,8)) {
                        scope.output(9); assert scope.result(42)==42; scope.note("field=3");
                    }
                    assert Log.messages.size()==3;
                    assert Log.messages.get(0).contains("phase=IN");
                    assert Log.messages.get(2).contains("out_known=1 out_id=9");
                    assert Log.messages.get(2).contains("result_known=1 result=42");
                    try (var scope=CausalityGuiTrace.begin("test","throw","event",11,0)) {
                        throw new IllegalStateException("expected");
                    } catch (IllegalStateException expected) {}
                    assert Log.messages.size()==5;
                    assert Log.messages.get(4).contains("op=throw phase=OUT");
                    Log.enabled=false;
                    CausalityGuiTrace.begin("test","off","event",0,0).close();
                    assert Log.messages.size()==5;
                }
            }
        ''')
        self.run_checked('javac', 'android/util/CausalityGuiTrace.java', 'android/util/Log.java',
                         'android/os/Process.java', 'Test.java')
        self.run_checked('java', '-ea', '-cp', str(self.path), 'Test')


if __name__ == '__main__':
    unittest.main()

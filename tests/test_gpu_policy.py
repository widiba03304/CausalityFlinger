"""Prevent host GPU leakage and verify CUDA ordinal remapping inside containers."""
import importlib.util,os,pathlib,subprocess,unittest
from unittest import mock
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gpu_policy',ROOT/'scripts/gpu_policy.py')
policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)

class GpuPolicyTest(unittest.TestCase):
    def apply(self,inside,nodes,selection=None):
        env={} if selection is None else {'CAUSALITY_GPU_DEVICES':selection}
        with mock.patch.dict(os.environ,env,clear=True),mock.patch.object(pathlib.Path,'exists',return_value=inside),mock.patch.object(pathlib.Path,'glob',return_value=[pathlib.Path('/dev/nvidia'+str(n)) for n in nodes]):
            return policy.apply_gpu_policy()
    def test_host_defaults_to_allowed_devices(self):
        self.assertEqual(self.apply(False,range(8))['cuda_visible_devices'],'6,7')
    def test_container_physical_seven_becomes_logical_zero(self):
        self.assertEqual(self.apply(True,[7],'7'),{'physical_devices':'7','cuda_visible_devices':'0','container':True})
    def test_explicit_host_benchmark_maps_dedicated_gpu_to_zero(self):
        env = {'CAUSALITY_GPU_SCOPE': 'host-benchmark', 'CAUSALITY_GPU_DEVICES': '3'}
        with mock.patch.dict(os.environ, env, clear=True):
            args = policy.docker_gpu_args('3')
            self.assertEqual(args[1], '"device=3"')
            self.assertIn('CAUSALITY_GPU_SCOPE=host-benchmark', args)
            with mock.patch.object(pathlib.Path, 'exists', return_value=True), \
                    mock.patch.object(pathlib.Path, 'glob', return_value=[pathlib.Path('/dev/nvidia3')]):
                self.assertEqual(policy.apply_gpu_policy(),
                                 {'physical_devices': '3', 'cuda_visible_devices': '0', 'container': True})
    def test_subset_in_two_device_container_maps_ordinal(self):
        self.assertEqual(self.apply(True,[6,7],'7')['cuda_visible_devices'],'1')
    def test_forbidden_exposed_container_device_fails(self):
        with self.assertRaises(RuntimeError):self.apply(True,[0,7])
    def test_forbidden_or_ambiguous_requests_fail(self):
        for value in ['0','5','8','all','6,0','6,6','7,7','GPU-anything','']:
            with self.subTest(value=value),self.assertRaises(RuntimeError):self.apply(False,range(8),value)
    def test_shell_rejects_before_launch(self):
        env={**os.environ,'CAUSALITY_GPU_DEVICES':'0'}
        result=subprocess.run(['bash','-c','source scripts/gpu-policy.sh || exit 1; echo MUST_NOT_RUN'],cwd=ROOT,env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0);self.assertNotIn('MUST_NOT_RUN',result.stdout)
    def test_legacy_cuda_override_is_replaced(self):
        env={**os.environ,'CUDA_VISIBLE_DEVICES':'0'};env.pop('CAUSALITY_GPU_DEVICES',None)
        result=subprocess.check_output(['bash','-c','source scripts/gpu-policy.sh || exit 1; echo "$CUDA_VISIBLE_DEVICES"'],cwd=ROOT,env=env,text=True)
        self.assertEqual(result.strip(),'6,7')
    def test_project_entrypoints_include_guard(self):
        for path in list((ROOT/'scripts').glob('*.py'))+list((ROOT/'benchmarks').glob('*.py')):
            if path.name=='gpu_policy.py':continue
            with self.subTest(path=path.name):self.assertIn('from gpu_policy import',path.read_text())
        for path in (ROOT/'scripts').glob('*.sh'):
            if path.name!='gpu-policy.sh':self.assertIn('gpu-policy.sh',path.read_text(),path.name)

if __name__=='__main__':unittest.main()

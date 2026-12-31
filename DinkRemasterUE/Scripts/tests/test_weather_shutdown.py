"""The weather route ends indoors and must complete Vulkan shutdown."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location(
    'weather_benchmark', Path(__file__).resolve().parents[1] / 'perf' / 'check_weather.py')
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


class WeatherShutdown(unittest.TestCase):
    def test_after_route_summary(self):
        prefix = 'DINK PERF: wrote bench_summary.json\nLogExit: Exiting.\n'
        end = 'Log file closed, 12/28/26 13:45:16\n'
        benchmark.check_shutdown(prefix + 'LogVulkanRHI: Display: Shutdown\n' + end)
        for warning in ('FVulkanSubresourceAllocator has unfreed Image resources',
                        ' ** LEAK 000 [05d04000-0067c008] 6750216 ImageRT',
                        'Found 1 unfreed allocations!'):
            with self.subTest(warning=warning), self.assertRaisesRegex(ValueError, 'Vulkan'):
                benchmark.check_shutdown(prefix + 'LogVulkanRHI: Warning: ' + warning + '\n' + end)

    def test_incomplete_log(self):
        with self.assertRaisesRegex(ValueError, 'Missing shutdown'):
            benchmark.check_shutdown('DINK PERF: wrote bench_summary.json\n')

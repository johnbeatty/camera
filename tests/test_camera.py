"""omarchy-camera: which nodes are cameras, how a frame is laid out, turned and fitted, and
that its converter reads a padded NV12 frame as ffmpeg does. No camera is needed."""
import ctypes
import importlib.machinery
import importlib.util
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
BIN = PROJECT / 'bin'
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader('omarchy_camera', str(BIN / 'omarchy-camera'))
spec = importlib.util.spec_from_loader(loader.name, loader)
cam = importlib.util.module_from_spec(spec)
loader.exec_module(cam)

ISP = cam.CAP_VIDEO_CAPTURE | cam.CAP_STREAMING
M2M = cam.CAP_VIDEO_M2M_MPLANE | cam.CAP_STREAMING


def fake_v4l2(nodes):
    def probe(path):
        value = nodes[path]
        if isinstance(value, OSError):
            raise value
        return value
    return probe


def node(card, caps=ISP, formats=(cam.NV12, cam.YUYV), orientation=None, rotation=None):
    return {'card': card, 'caps': caps, 'formats': list(formats), 'orientation': orientation,
            'sensor_rotation': rotation}


class Discovery(unittest.TestCase):
    def test_an_isp_with_three_cameras_beside_codecs(self):
        # What d111 shows: three ISP nodes among the JPEG, AVE and VXD codec nodes.
        nodes = {
            '/dev/video0': node('Rear camera', orientation=cam.ORIENTATION_BACK, rotation=270),
            '/dev/video1': node('Telephoto camera', orientation=cam.ORIENTATION_BACK, rotation=270),
            '/dev/video2': node('Front camera', orientation=cam.ORIENTATION_FRONT, rotation=270),
            '/dev/video3': node('apple-ave', caps=M2M),
            '/dev/video4': node('apple-vxd', caps=M2M),
            '/dev/video10': node('apple-jpeg-dec', caps=cam.CAP_VIDEO_M2M | cam.CAP_STREAMING),
            '/dev/video11': node('apple-jpeg-enc', caps=cam.CAP_VIDEO_M2M | cam.CAP_VIDEO_CAPTURE | cam.CAP_STREAMING),
        }
        cameras, errors = cam.find_cameras(list(reversed(nodes)), fake_v4l2(nodes))
        self.assertEqual([c.path for c in cameras], ['/dev/video0', '/dev/video1', '/dev/video2'])
        self.assertEqual([c.label for c in cameras], ['Rear', 'Telephoto', 'Front'])
        self.assertEqual(errors, [])
        rear, _, front = cameras
        self.assertEqual((rear.rotation, rear.mirrored), (90, False))
        self.assertEqual((front.rotation, front.mirrored), (90, True))
        self.assertEqual(rear.pixelformat, cam.NV12)

    def test_two_cameras_and_a_webcam(self):
        # A board whose ISP has two cameras, and a USB webcam that captures only YUYV
        # and says nothing of its mounting: shown as it comes, not mirrored.
        nodes = {'/dev/video0': node('Rear camera', rotation=270, orientation=cam.ORIENTATION_BACK),
                 '/dev/video1': node('Front camera', rotation=270, orientation=cam.ORIENTATION_FRONT),
                 '/dev/video5': node('HD Webcam C270', formats=[cam.YUYV, cam.fourcc('MJPG')]),
                 '/dev/video6': node('HD Webcam C270', caps=0x00800000 | cam.CAP_STREAMING, formats=[])}
        cameras, _ = cam.find_cameras(list(nodes), fake_v4l2(nodes))
        self.assertEqual([c.label for c in cameras], ['Rear', 'Front', 'HD Webcam C270'])
        webcam = cameras[2]
        self.assertEqual((webcam.rotation, webcam.mirrored, webcam.pixelformat), (0, False, cam.YUYV))

    def test_a_board_without_a_camera(self):
        nodes = {'/dev/video0': node('apple-vxd', caps=M2M),
                 '/dev/video1': node('MJPEG only', formats=[cam.fourcc('MJPG')])}
        self.assertEqual(cam.find_cameras(list(nodes), fake_v4l2(nodes)), ([], []))
        self.assertEqual(cam.find_cameras([], fake_v4l2({})), ([], []))

    def test_a_node_it_may_not_open_is_reported(self):
        nodes = {'/dev/video0': PermissionError(13, 'Permission denied')}
        self.assertEqual(cam.find_cameras(list(nodes), fake_v4l2(nodes)), ([], ['/dev/video0: Permission denied']))

    def test_same_names_are_told_apart(self):
        nodes = {'/dev/video0': node('USB Camera'), '/dev/video2': node('USB Camera')}
        cameras, _ = cam.find_cameras(list(nodes), fake_v4l2(nodes))
        self.assertEqual([c.label for c in cameras], ['USB Camera (video0)', 'USB Camera (video2)'])

    def test_largest_still_size(self):
        self.assertEqual(cam.largest_size([(1920, 1080), (4032, 3024), (1280, 720)]), (4032, 3024))
        self.assertIsNone(cam.largest_size([]))


class Layout(unittest.TestCase):
    def test_v4l2_structures_have_the_kernels_sizes(self):
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest('the sizes below are a 64-bit kernel\'s')
        self.assertEqual(ctypes.sizeof(cam.Capability), 104)
        self.assertEqual(ctypes.sizeof(cam.FmtDesc), 64)
        self.assertEqual(ctypes.sizeof(cam.Format), 208)
        self.assertEqual(ctypes.sizeof(cam.RequestBuffers), 20)
        self.assertEqual(ctypes.sizeof(cam.Buffer), 88)
        self.assertEqual(ctypes.sizeof(cam.FrmSizeEnum), 44)
        # As <linux/videodev2.h> numbers them.
        self.assertEqual(cam.VIDIOC_QUERYCAP, 0x80685600)
        self.assertEqual(cam.VIDIOC_S_FMT, 0xc0d05605)
        self.assertEqual(cam.VIDIOC_DQBUF, 0xc0585611)
        self.assertEqual(cam.VIDIOC_STREAMON, 0x40045612)

    def test_nv12_planes_honour_the_stride(self):
        # The front camera: 3088 pixels in rows of 3136 bytes.
        pointers, strides = cam.source_planes(1000, cam.NV12, 3136, 2320)
        self.assertEqual(pointers, [1000, 1000 + 3136 * 2320])
        self.assertEqual(strides, [3136, 3136])

    def test_a_flip_reads_from_the_last_row(self):
        pointers, strides = cam.source_planes(0, cam.NV12, 1280, 720, vflip=True)
        self.assertEqual(pointers, [1280 * 719, 1280 * 720 + 1280 * 359])
        self.assertEqual(strides, [-1280, -1280])
        self.assertEqual(cam.source_planes(0, cam.YUYV, 2560, 720, vflip=True), ([2560 * 719], [-2560]))

    def test_fit_turns_and_letterboxes(self):
        # 1280x720 turned a quarter on a 1296x2304 portrait window: it fills it.
        self.assertEqual(cam.fit(1280, 720, 90, 1296, 2304), ((2304, 1296), (1296, 2304)))
        # A taller window than 16:9: bars above and below.
        self.assertEqual(cam.fit(1280, 720, 90, 1080, 2400), ((1920, 1080), (1080, 1920)))
        # No turn, a landscape window: bars at the sides.
        self.assertEqual(cam.fit(640, 480, 0, 1920, 1080), ((1440, 1080), (1440, 1080)))
        self.assertEqual(cam.fit(1280, 720, 90, 0, 0), ((0, 0), (0, 0)))

    def test_still_names_do_not_overwrite(self):
        import datetime
        with tempfile.TemporaryDirectory() as folder:
            when = datetime.datetime(2026, 12, 3, 14, 30, 5)
            first = cam.still_path(folder, when)
            self.assertEqual(first.name, 'Photo 2026-12-03 14.30.05.jpg')
            first.write_bytes(b'')
            self.assertEqual(cam.still_path(folder, when).name, 'Photo 2026-12-03 14.30.05 2.jpg')


def _scaler():
    try:
        return cam.Scaler()
    except OSError:
        return None


SAMPLES = Path(os.environ.get('OMARCHY_CAMERA_SAMPLES', '/nonexistent'))


@unittest.skipUnless(_scaler() and shutil.which('ffmpeg'), 'libswscale and ffmpeg are needed')
class Conversion(unittest.TestCase):
    """The converter against ffmpeg, on a synthetic padded frame, or on the bring-up's
    frames when OMARCHY_CAMERA_SAMPLES names their folder."""

    def convert(self, data, width, height, stride, vflip=False):
        scaler = cam.Scaler()
        self.addCleanup(scaler.close)
        src = (ctypes.c_char * len(data)).from_buffer(data)
        out = bytearray(width * height * 4)
        dst = (ctypes.c_char * len(out)).from_buffer(out)
        scaler.scale(ctypes.addressof(src), cam.NV12, width, height, stride, ctypes.addressof(dst), width, height,
                     width * 4, vflip=vflip, flags=cam.SWS_BILINEAR)
        del src, dst
        return out

    def reference(self, path, width, height, stride, vflip=False):
        filters = f'crop={width}:{height}:0:0' + (',vflip' if vflip else '')
        return subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'nv12',
                               '-s', f'{stride}x{height}', '-i', str(path), '-vf', filters, '-frames:v', '1',
                               '-f', 'rawvideo', '-pix_fmt', 'bgr0', '-'],
                              capture_output=True, check=True, timeout=60).stdout

    def assert_close(self, ours, theirs, width, height):
        self.assertEqual(len(ours), len(theirs))
        # Scalers round and interpolate edges a little differently; a misread
        # stride or chroma plane is off everywhere.
        diffs = []
        for y in range(0, height, max(1, height // 37)):
            for x in range(0, width, max(1, width // 41)):
                at = (y * width + x) * 4
                diffs += [abs(a - b) for a, b in zip(ours[at:at + 3], theirs[at:at + 3])]
        self.assertLessEqual(sum(diffs) / len(diffs), 2)
        self.assertLessEqual(max(diffs), 32)

    def check(self, path, width, height, stride):
        data = bytearray(path.read_bytes())
        for vflip in (False, True):
            ours = self.convert(data, width, height, stride, vflip)
            self.assert_close(ours, self.reference(path, width, height, stride, vflip), width, height)

    def test_padded_frame(self):
        # Smooth ramps, so that scalers' interpolation cannot differ, and padding
        # far from them, so that a misread stride shows.
        width, height, stride = 310, 232, 320
        frame = bytearray()
        for y in range(height):
            frame += bytes(x * 200 // width + y * 50 // height if x < width else 0x10 for x in range(stride))
        for y in range(height // 2):
            frame += bytes((100 + x * 40 // width if x % 2 else 100 + y * 80 // height) if x < width else 0xf0
                           for x in range(stride))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'frame.nv12'
            path.write_bytes(frame)
            self.check(path, width, height, stride)

    @unittest.skipUnless((SAMPLES / 'new-front.nv12').exists(), 'no bring-up frames')
    def test_bring_up_frames(self):
        self.check(SAMPLES / 'new-front.nv12', 3088, 2320, 3136)
        self.check(SAMPLES / 'new-rear.nv12', 4032, 3024, 4032)


class Shipping(unittest.TestCase):
    def test_command_and_launcher_entry(self):
        script = BIN / 'omarchy-camera'
        self.assertTrue(os.access(script, os.X_OK))
        # Omarchy lists its commands by this line.
        self.assertRegex(script.read_text(), r'(?m)^# omarchy:summary=')
        entry = (PROJECT / 'data/org.omarchy.camera.desktop').read_text()
        self.assertIn('Exec=omarchy-camera\n', entry)
        self.assertIn('Icon=org.omarchy.camera\n', entry)
        self.assertIn(f'StartupWMClass={cam.APP_ID}\n', entry)

    def test_make_install_lays_out_the_package(self):
        if not shutil.which('make'):
            self.skipTest('make is needed')
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(['make', '-s', '-C', str(PROJECT), 'install', f'DESTDIR={root}'], check=True, timeout=60)
            files = sorted(str(p.relative_to(root)) for p in Path(root).rglob('*') if p.is_file())
            self.assertEqual(files, ['usr/bin/omarchy-camera', 'usr/share/applications/org.omarchy.camera.desktop',
                                     'usr/share/icons/hicolor/scalable/apps/org.omarchy.camera.svg'])
            self.assertTrue(os.access(Path(root, 'usr/bin/omarchy-camera'), os.X_OK))

    def test_versions_agree(self):
        pkgver = re.search(r'(?m)^pkgver=(.+)$', (PROJECT / 'pkgbuild/PKGBUILD').read_text()).group(1)
        self.assertEqual(pkgver, cam.VERSION)


if __name__ == '__main__':
    unittest.main()

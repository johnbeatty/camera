# Camera

A camera viewer for [Omarchy A](https://github.com/OrchardLinux/omarchy-a) on
iPhones and iPads, made for a finger: one camera's live picture full screen,
a button per camera (Rear, Telephoto, Front on an iPhone 7 Plus) and a
shutter that saves a full-resolution photo to Pictures. Nothing else: no
video, zoom or settings.

It works with any V4L2 camera that streams NV12 or YUYV, an Apple ISP's or a
USB webcam's, and finds them by what each node reports, not by the board:

- every `/dev/video*` that captures by streaming is a camera, and codec
  (memory-to-memory) nodes are not;
- the picture is turned by the node's `V4L2_CID_CAMERA_SENSOR_ROTATION` and a
  front camera's preview (`V4L2_CID_CAMERA_ORIENTATION`) is mirrored, as people
  expect to see themselves; photos are upright and not mirrored;
- a device without a camera says so.

## How

Python 3 and GTK3, one file, no build step, and nothing the desktop does not
already have: no numpy and no pycairo. A capture thread reads the camera
through V4L2's mmap streaming (ioctl and mmap by ctypes), converts each frame
to RGB with ffmpeg's libswscale, and hands it to the window, dropping frames
the window cannot keep up with. The window draws it with libcairo, turning
and scaling it in one nearest-filtered step at the screen's own pixel scale.
Only one camera streams at a time: a switch stops, unmaps and closes the old
node before the next opens, as an ISP that serves one camera at a time needs.

On an iPhone 7 Plus (Apple A10) every camera shows 1920x1080 at 30 fps with
the system 45% busy; a photo is the camera's largest mode (12 MP on the rear
cameras).

## Install

On Omarchy A it is the `omarchy-camera` package in `[orchard]`. From a
checkout, as root:

    make install          # PREFIX=/usr, DESTDIR= for packaging

It needs `python`, `python-gobject`, `gtk3`, `gdk-pixbuf2`, `cairo` and
`ffmpeg` (for libswscale). Run `omarchy-camera`, or Camera in the launcher.

Scripts can pick a camera or take a photo through the app's actions:

    gdbus call --session --dest org.omarchy.camera --object-path /org/omarchy/camera \
      --method org.gtk.Actions.Activate camera "[<'Front'>]" {}
    gdbus call --session --dest org.omarchy.camera --object-path /org/omarchy/camera \
      --method org.gtk.Actions.Activate photo [] {}

It prints the frame rate it captures and shows, once a second, on stderr.

## Tests

    make check

No camera or display needed: camera discovery from fake V4L2 answers, the
V4L2 structures against the kernel's sizes, frame layout with padded rows,
the turn and fit, photo names, and, where ffmpeg and libswscale are
installed, the converter against ffmpeg's output on a padded NV12 frame.

## License

MIT; see [LICENSE](LICENSE).

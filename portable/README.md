# Building the offline Windows edition

Build on Windows x64 using CPython 3.12 with msilib, olefile 0.47 and the
Microsoft x64 Native Tools Command Prompt. Use a new working directory.
The build reads local inputs only. It never runs the Tcl/Tk installer.

Keep this directory under portable/ in the SpikeLedger source tree. The
portable ZIP includes the launcher sources here, start.py in runtime, the
application source in runtime/spikeledger and examples in examples/.
Use the matching desktop.py with the bundled_model and example_csv options.
The source distribution stays model-free. The portable distribution includes
the pinned model and its original notice.

1. Put the Python 3.12.10 Windows x64 embeddable ZIP and amd64/tcltk.msi
   from https://www.python.org/ftp/python/3.12.10/ in the input directory.
2. Place the exact PyPI wheels from inputs.json in its wheels/ directory.
   Use the listed x64 VC143.CRT redistributables from Visual Studio 2022
   and the unmodified checkpoint linked in NOTICES.txt. Check signatures
   and review redistribution terms before building.
3. From the input directory, compile the launcher and run the builder.
   Supply the paths to portable, the CRT directory, the model and a new
   staging directory in place of the example names below.

~~~bat
cl /nologo /utf-8 /O2 /MT /W3 portable\SpikeLedger.c /link user32.lib /subsystem:windows /out:SpikeLedger.exe
python portable\build.py . CRT model_aied.pt stage
~~~

4. Package only stage/SpikeLedger, retaining LICENSE, NOTICES.txt and all
   dependency notices. Use a fresh extraction path and test both demo modes,
   external import, review, resume and merge before distribution.

Run `SpikeLedger.exe --self-test` and wait for exit code 0 to verify basic Tk
startup, the example packet and offline scoring on synthetic data. This
noninteractive check uses a temporary output folder. It does not test a
particular browser or indicate clinical accuracy.

The 12-event review demo uses the template detector. To test CNN scoring
use Load example data and Run. The two outputs need not contain the same
events. Each receipt belongs only with the directory that generated it.

# Validation — October 14, 2026

Executed with bundled Python 3.12 and pytest 9.1.1 installed into a temporary
workspace folder. The default suite produced:

```text
19 passed in 0.04s
```

The module demo was executed with src on PYTHONPATH and produced:

```text
Altitude: 400 km
Circular speed: 7.673 km/s
Orbital period: 92.41 minutes
```

The separate exercise suite was not run; its functions intentionally raise
NotImplementedError and will fail those tests until implemented.

The system Windows Python alias could not launch. The bundled runtime's venv
creation failed during ensurepip, so the README's fresh-install and virtual
environment workflow was not verified here. Core tests and demo used the
bundled interpreter directly; no system Python installation was changed.

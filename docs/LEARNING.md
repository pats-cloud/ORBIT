# Your first orbit

## The physical model

Imagine a satellite moving sideways while gravity continuously bends its path.
In a circular orbit gravity supplies exactly the inward acceleration needed
to keep turning. There is no continuous engine thrust in this ideal model.

Newton's gravitational acceleration is mu/r^2. Circular motion needs v^2/r.
Equating them gives v^2 = mu/r, so **v = sqrt(mu/r)**.
Here mu = GM is the central body's gravitational parameter, in m^3/s^2.
The satellite's mass cancels out.

One lap covers 2*pi*r meters. Time is distance divided by speed:
**T = 2*pi*r/v**, equivalently **2*pi*sqrt(r^3/mu)**.
The units check: (m^3/s^2)/m = m^2/s^2, whose square root is m/s.

Always use distance from Earth's CENTER: r = Earth radius + altitude.
A 400 km altitude becomes 400,000 m, giving r = 6,771,000 m in our model.
Expect about 7.673 km/s and 92.41 minutes per orbit.
Doubling altitude does not double r. At greater r, speed decreases and period
increases. Our spherical Earth radius and fixed mu are educational constants.
We omit drag, Earth flattening, the Moon/Sun, and satellite interactions;
low orbits in this model can therefore be mathematically valid but unrealistic.

## Understand the code

`def` introduces a function. Parameters are inputs; `return` produces its result.
`: float` and `-> float` document expected numeric types, without enforcing them
at runtime. `mu=...` supplies a default that tests can replace with a toy system.
`ValueError` signals invalid numeric input. `isfinite` excludes infinity and NaN.
The leading underscore on `_positive` means an internal helper by convention.
This API expects real numeric inputs; strings are not converted automatically.

`pytest.approx` compares floating-point values within a tolerance. Tests include
rounded physical benchmarks, a hand-solvable toy system, scaling laws, and
invalid inputs. Matching one example alone would not establish correctness.

## Exercise 1: escape speed

Try deriving `escape_speed` before reading the worked example in
`src/orbit/exercises.py`. Energy per unit mass is
v^2/2 - mu/r. To just escape, the satellite can arrive infinitely far away
with zero speed, so total energy is zero. Solve for v on paper, then translate
your expression into Python. Import what you need from `math`.
Reject nonfinite and nonpositive radius and mu, as the core functions do.
Run `python -m pytest exercise_tests -q` using your environment's Python.
Hint: the answer should be sqrt(2) times circular speed at the same radius.

## Exercise 2: energy in a circular orbit

Derive `specific_orbital_energy`. Start with v^2/2 - mu/r and substitute
v^2 = mu/r. Simplify before writing code. Why is the answer negative? Why
does raising the orbit make it less negative? Use J/kg, equivalent to m^2/s^2.
Compare your result with the worked example and the radius-doubling test in
`exercise_tests/test_exercises.py`.

## Exercise 3: make the demo yours

Write a function that takes a list of altitudes in km and prints a table of
altitude, speed, and period. Reuse the core functions; keep conversions at the
input/output boundary. Try 200, 400, 800, and 35,786 km. Add your own test
that period increases across this sequence. Keep the calculation functions
free of printing so they remain easy to test.

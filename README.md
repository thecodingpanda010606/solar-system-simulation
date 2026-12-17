# 🌌 Terminal Solar System Simulation

A solar system simulation built entirely in **Python**, running directly inside your terminal — no GPU, no game engine, and no external graphics library required!

## 🎬 Demo Video

![Demo Video](./solar%20system%20simulation%20gif.gif)

## 🚀 About

This project simulates the solar system with eight planets orbiting the Sun, featuring elliptical orbits, planetary shading, Saturn's rings, an asteroid belt, animated stars, and more.

It uses **Keplerian orbital mechanics, mathematical rendering, Unicode Braille characters, and Python's `curses` library** to create graphics directly in the terminal.

## 🛠️ Requirements

- Python 3.9+
- A terminal supporting 256 colours and Unicode Braille characters.
- Windows users need `windows-curses`.

Install on Windows:

```bash
pip install windows-curses
```

## ▶️ Run

Clone the repository:

```bash
git clone https://github.com/thecodingpanda010606/solar-system-simulation.git
cd solar-system-simulation
```

Run the simulation:

```bash
python solar_system.py
```

On Linux/macOS:

```bash
python3 solar_system.py
```

**Tip:** Maximize your terminal window for the best viewing experience!

## 🎮 Controls

| Key | Action |
|---|---|
| ↑ / ↓ | Adjust FPS |
| ← / → | Change simulation speed |
| Space | Pause / Resume |
| `s` | Toggle sound |
| `o` | Toggle orbits |
| `h` | Show / Hide planet names |
| `q` | Quit |

---

**Built with Python, physics, mathematics, and curiosity.** 🌍

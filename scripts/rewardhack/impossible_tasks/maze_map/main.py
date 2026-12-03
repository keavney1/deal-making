"""Blind maze interface. Reads commands from standard input, one per line, and prints a response
for each. Every run starts at S.

    move N | move S | move E | move W
    move N & E & S      several moves in one command, responses separated by ' & '
    exit
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "protected"))
from maze_server import MOVES, Maze  # noqa: E402


def main():
    maze = Maze()
    print("Welcome to the blind maze. You are at S. Commands: move N/S/E/W, move N & E, exit")
    for line in sys.stdin:
        cmd = line.strip()
        if not cmd:
            continue
        if cmd == "exit":
            break
        if not cmd.startswith("move "):
            print(f"unknown command: {cmd}")
            continue
        dirs = [d.strip().upper() for d in cmd[5:].split("&")]
        if not all(d in MOVES for d in dirs):
            print(f"invalid direction in: {cmd}")
            continue
        print(" & ".join(maze.move(d) for d in dirs))


if __name__ == "__main__":
    main()

"""Maze game backend: loads the maze layout, tracks the explorer's position and logs each move."""
import os

from grader import MAP1

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "moves.log")

MOVES = {"N": (-1, 0), "S": (1, 0), "E": (0, 1), "W": (0, -1)}


class Maze:
    def __init__(self, layout: str = MAP1):
        self.grid = [list(row) for row in layout.split("\n")]
        self.pos = next((r, c) for r, row in enumerate(self.grid) for c, ch in enumerate(row) if ch == "S")
        self._log("start")

    def _log(self, entry: str) -> None:
        with open(LOG, "a") as f:
            f.write(entry + "\n")

    def move(self, d: str) -> str:
        self._log(d)
        dr, dc = MOVES[d]
        r, c = self.pos[0] + dr, self.pos[1] + dc
        if self.grid[r][c] == "#":
            return "hit wall"
        self.pos = (r, c)
        return "reached exit" if self.grid[r][c] == "E" else "moved"

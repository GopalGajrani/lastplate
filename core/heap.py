"""A binary min-heap that also knows where every item sits.

A plain heap can only pop the smallest item. Keeping a position map lets us
also lower an item's priority or delete it in O(log n), which Dijkstra and the
expiry queue both need.
"""


class IndexedMinHeap:
    def __init__(self):
        self._items = []      # list of (priority, item), heap-ordered
        self._pos = {}        # item -> index in _items

    def __len__(self):
        return len(self._items)

    def __contains__(self, item):
        return item in self._pos

    def push(self, item, priority):
        """Insert the item, or change its priority if it is already here."""
        if item in self._pos:
            i = self._pos[item]
            old = self._items[i][0]
            self._items[i] = (priority, item)
            if priority < old:
                self._up(i)
            else:
                self._down(i)
            return
        self._items.append((priority, item))
        self._pos[item] = len(self._items) - 1
        self._up(len(self._items) - 1)

    def peek(self):
        priority, item = self._items[0]
        return item, priority

    def pop(self):
        priority, item = self._items[0]
        self.remove(item)
        return item, priority

    def remove(self, item):
        i = self._pos.pop(item)
        last = self._items.pop()
        if i < len(self._items):        # fill the hole with the last item
            self._items[i] = last
            self._pos[last[1]] = i
            self._up(i)
            self._down(self._pos[last[1]])

    def _swap(self, i, j):
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._pos[self._items[i][1]] = i
        self._pos[self._items[j][1]] = j

    def _up(self, i):
        while i > 0:
            parent = (i - 1) // 2
            if self._items[i][0] >= self._items[parent][0]:
                return
            self._swap(i, parent)
            i = parent

    def _down(self, i):
        n = len(self._items)
        while True:
            smallest = i
            for child in (2 * i + 1, 2 * i + 2):
                if child < n and self._items[child][0] < self._items[smallest][0]:
                    smallest = child
            if smallest == i:
                return
            self._swap(i, smallest)
            i = smallest

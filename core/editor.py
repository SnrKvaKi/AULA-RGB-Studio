from core.layout import BLACK, gradient


class Editor:
    def __init__(self, colors=BLACK):
        self.colors = colors
        self.selection = set()
        self.past = []
        self.future = []
        self.clip = ()

    def commit(self, before):
        if before != self.colors:
            self.past = (self.past + [before])[-100:]
            self.future.clear()

    def change(self, colors):
        before = self.colors
        self.colors = colors
        self.commit(before)

    def history(self, redo=False):
        source, target = (self.future, self.past) if redo else (self.past, self.future)
        if source:
            target.append(self.colors)
            self.colors = source.pop()

    def paint(self, indices, colors, record=True):
        new = list(self.colors)
        for i, k in enumerate(sorted(indices)):
            new[k] = colors[i % len(colors)]
        if record:
            self.change(tuple(new))
        else:
            self.colors = tuple(new)

    def copy(self):
        self.clip = tuple(self.colors[i] for i in sorted(self.selection))

    def paste(self):
        if self.clip:
            self.paint(self.selection, self.clip)

    def gradient(self, stops, axis):
        keys = sorted(self.selection) or list(range(len(self.colors)))
        self.paint(keys, gradient(stops, axis, keys))

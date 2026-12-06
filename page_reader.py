from html.parser import HTMLParser
from collections import namedtuple

Anchor = namedtuple("Anchor", "href label")

class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = []
        self.in_title = False
        self.title = []
        self.words = []
        self.href = None
        self.label = []
        self.anchors = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg", "footer"}:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag == "title":
            self.in_title = True
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = []

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.href:
            self.anchors.append(Anchor(self.href, " ".join(self.label)))
            self.href = None

    def handle_data(self, data):
        value = data.strip()
        if self.hidden or not value:
            return
        if self.in_title:
            self.title.append(value)
        else:
            self.words.append(value)
        if self.href:
            self.label.append(value)

from .Qt import QtCore
from .Qt import QtGui
import os.path as path
import json

SYNTAX_DIR = path.join(path.split(path.realpath(__file__))[0], "syntax")


class BaseHighlighter(QtGui.QSyntaxHighlighter):

    def __init__(self, parent=None):
        super(BaseHighlighter, self).__init__(parent)

        self.json_data = {}
        self.highlightingRules = []
        self.singleLineCommentExpression = QtCore.QRegularExpression("//[^\n]*")
        self.commentStartExpression = QtCore.QRegularExpression("/\\*")
        self.commentEndExpression = QtCore.QRegularExpression("\\*/")
        self.multiLineCommentFormat = QtGui.QTextCharFormat()
        self.metadataStartExpression = QtCore.QRegularExpression("/\\*")
        self.metadataEndExpression = QtCore.QRegularExpression("\\*/")
        self.multiLineMetadataFormat = QtGui.QTextCharFormat()
        self.errorColor = QtGui.QColor(255, 255, 0)

    def loadSyntaxJSON(self, json_data):
        if json_data:
            self.json_data = json.load(json_data)

            # load syntax patterns
            for root in self.json_data:

                for key, data in self.json_data[root].items():
                    if root in ["comments", "metadata"]:
                        continue
                    _format = QtGui.QTextCharFormat()
                    if data.get("weight") == "bold":
                        _format.setFontWeight(QtGui.QFont.Bold)
                    if data.get("italic"):
                        _format.setFontItalic(True)
                    _syntaxColor = data.get("color", [128, 128, 128])
                    _format.setForeground(QtGui.QColor(*_syntaxColor))
                    _patterns = data.get("patterns", [])
                    for pat in _patterns:
                        self.highlightingRules.append((QtCore.QRegularExpression(pat), _format))

            for k in ["comments", "metadata"]:
                if k in self.json_data:
                    for key, data in self.json_data[k].items():
                        _format = QtGui.QTextCharFormat()
                        if data.get("weight") == "bold":
                            _format.setFontWeight(QtGui.QFont.Bold)
                        if data.get("italic"):
                            _format.setFontItalic(True)
                        _syntaxColor = data.get("color", [128, 128, 128])
                        _format.setForeground(QtGui.QColor(*_syntaxColor))

                        if key == 'single-line' and k == 'comments':
                            _patterns = data.get("patterns", [])
                            for pat in _patterns:
                                regex = QtCore.QRegularExpression(pat)
                                self.highlightingRules.append((regex, _format))
                                self.singleLineCommentExpression = regex
                        elif key == 'multi-line' and k == 'comments':
                            self.commentStartExpression = QtCore.QRegularExpression(str(data.get("start_pattern", "")))
                            self.commentEndExpression = QtCore.QRegularExpression(data.get("end_pattern", ""))
                            self.multiLineCommentFormat = _format
                        elif key == 'multi-line' and k == 'metadata':
                            self.metadataStartExpression = QtCore.QRegularExpression(str(data.get("start_pattern", "")))
                            self.metadataEndExpression = QtCore.QRegularExpression(data.get("end_pattern", ""))
                            self.multiLineMetadataFormat = _format

    def highlightBlock(self, text):
        for pattern, fmt in self.highlightingRules:
            iter = pattern.globalMatch(text)
            while iter.hasNext():
                m = iter.next()
                length = m.capturedLength()
                self.setFormat(m.capturedStart(), length, fmt)

        self.setCurrentBlockState(0)

        startIndex = 0
        if self.previousBlockState() != 1:
            m = self.commentStartExpression.match(text)
            startIndex = m.capturedStart()

            # Single line comments before a multi-line comments don't start a multi-line comment
            singleIndex = self.singleLineCommentExpression.match(text, startIndex).capturedStart()
            if singleIndex >= 0 and singleIndex < startIndex:
                startIndex = -1

        while startIndex >= 0:
            commentEnd_match = self.commentEndExpression.match(text, startIndex)
            endIndex = commentEnd_match.capturedStart()

            if endIndex == -1:
                self.setCurrentBlockState(1)
                commentLength = len(text) - startIndex
            else:
                commentLength = endIndex - startIndex + commentEnd_match.capturedLength()

            self.setFormat(startIndex, commentLength, self.multiLineCommentFormat)
            startIndex = self.commentStartExpression.match(text, startIndex + commentLength).capturedStart()

        startIndex = 0
        if self.previousBlockState() != 2:
            metadata_match = self.metadataStartExpression.match(text)
            startIndex = metadata_match.capturedStart()

            # Single line comments before a multi-line comments don't start a multi-line comment
            singleIndex = self.singleLineCommentExpression.match(text, startIndex).capturedStart()
            if singleIndex >= 0 and singleIndex < startIndex:
                startIndex = -1

            # Also multi-line comments starting, OR being INSIDE one...
            multiIndex = self.commentStartExpression.match(text, startIndex).capturedStart()
            if multiIndex >= 0 and multiIndex < startIndex  or self.previousBlockState() == 1:
                startIndex = -1


        while startIndex >= 0:
            metaDataEnd_match = self.metadataEndExpression.match(text, startIndex)
            endIndex = metaDataEnd_match.capturedStart()

            if endIndex == -1:
                self.setCurrentBlockState(2)
                metadataLength = len(text) - startIndex
            else:
                metadataLength = endIndex - startIndex + metaDataEnd_match.capturedLength()

            self.setFormat(startIndex, metadataLength, self.multiLineMetadataFormat)
            startIndex = self.metadataStartExpression.match(text, startIndex + metadataLength).capturedStart()


class CppHighlighter(BaseHighlighter):

    FILE_PATH = path.join(SYNTAX_DIR, "cpp.json")

    def __init__(self, parent=None):
        super(CppHighlighter, self).__init__(parent)

        json_data = open(self.FILE_PATH, 'rb')
        self.loadSyntaxJSON(json_data)


class OSLHighlighter(BaseHighlighter):

    FILE_PATH = path.join(SYNTAX_DIR, "osl.json")

    def __init__(self, parent=None):
        super(OSLHighlighter, self).__init__(parent)

        json_data = open(self.FILE_PATH, 'rb')
        self.loadSyntaxJSON(json_data)

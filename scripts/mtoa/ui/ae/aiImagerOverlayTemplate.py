import maya.cmds as cmds
import maya.mel
from mtoa.ui.ae.templates import TranslatorControl
from mtoa.ui.ae.shaderTemplate import ShaderAETemplate
from mtoa.ui.ae.aiImagersBaseTemplate import ImagerBaseUI, registerImagerTemplate
from mtoa.ui.ae.utils import AttrControlGrp
from mtoa.ui.qt import toQtObject, dpiScale, toMayaName, clearWidget, setStaticSize
from mtoa.ui.qt.Qt import QtWidgets, QtCore, QtGui
from mtoa.utils import string_escape
import arnold

OVERLAY_TOKENS = [
    "<arnold_version>",
    "<author>", # MtoA token
    "<camera>",
    "<cpu_info>",
    "<date>",
    "<dcc_version>", # Maya Version
    "<fov>",
    "<fps>",
    "<frame>",
    "<frame_time>",
    "<gpu_driver>",
    "<gpu_info>",
    "<gpu_memory>",
    "<hostname>",
    "<memory>",
    "<os>",
    "<plugin_version>", # MtoA version
    "<render_device>",
    "<render_device_info>",
    "<render_layer>",
    "<resolution>",
    "<samples>",
    "<scene>",
    "<time>",
    "<timecode>",
    "<node:node_name.parameter>"
]

OVERLAY_TOKEN_PRESETS = [
   "<frame_time> |  <resolution> |  <render_device> |  <camera> |  <samples>"
]

EDITOR_FONT_SIZE = 12
class FontEditorWidget(QtWidgets.QFrame):

    def __init__(self, parent = None, nodeName = None):
        super(FontEditorWidget, self).__init__(parent=parent)
        self.nodeName = nodeName
        sizePolicy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.mainLayout = QtWidgets.QVBoxLayout(self)
        self.setSizePolicy(sizePolicy)
        
        self.lockUpdates = False
        self.preventSecondaryUpdate = False
        
        self._fonts = {}
        self._callbacks = {}
        
        self.createCustomWidgets()
        self.createAttributeCallback("font", self.updateFont)
        self.createAttributeCallback("text", self.updateTextValues)
        cmds.scriptJob(uiDeleted=[cmds.setParent(q=True), self.onClose], runOnce=True)
    
    def nodeAttr(self, attr):
        return self.nodeName + '.' + attr
    
    def loadFontList(self):
        theseFamilies = set()
        for family in self._fonts.keys():
            theseFamilies.add(family)
        theseFamilies = sorted(theseFamilies)

        #add them to the style menu
        self.font_menu.clear()
        model = self.font_menu.model()
        for thisFamily in theseFamilies:
            item = QtGui.QStandardItem(thisFamily)
            font = QtGui.QFont(thisFamily, 11)
            item.setFont(font)
            model.appendRow(item)
            
    def loadStyleList(self):
        font = self.font_menu.currentText()
        theseStyles = set()
        for style in self._fonts.get(font, []):
            theseStyles.add(style)
        theseStyles = sorted(theseStyles)

        #add them to the style menu
        self.font_style_menu.clear()
        model = self.font_style_menu.model()
        for thisStyle in theseStyles:
            item = QtGui.QStandardItem(thisStyle)
            model.appendRow(item)
    
    def initFontDictionary(self):
        self._fonts['default'] = []
        families = arnold.AiFontGetFamilies()
        for i in range(arnold.AiArrayGetNumElements(families)):
            family = arnold.AiArrayGetStr(families, i)
            self._fonts[family] = []
            styles = arnold.AiFontGetStyles(family)
            for j in range(arnold.AiArrayGetNumElements(styles)):
                font = arnold.AiArrayGetStr(styles, j)
                self._fonts[family].append(font)        
        
    def createCustomWidgets(self):

        comboStyle = '''
            QComboBox {
                border: %dpx solid rgba(93,93,93,255);
                border-radius: %dpx;
            }

            QComboBox::drop-down {
                background: rgba(93,93,93,255);
                width: %dpx;
            }

            QComboBox::down-arrow {
                width: %d;
                height: %d;
                border-left: %dpx solid rgba(93,93,93,255);
                border-right: %dpx solid rgba(93,93,93,255);
                border-top: %dpx solid rgba(187,187,187,255);
            }
            ''' % (dpiScale(1), dpiScale(2), dpiScale(18), dpiScale(0), dpiScale(0), dpiScale(4), dpiScale(4), dpiScale(4))
        
        self.actionsFrame = QtWidgets.QFrame(self)
        self.actionsLayout = QtWidgets.QHBoxLayout(self.actionsFrame)
        self.actionsFrame.setLayout(self.actionsLayout)

        self.font_menu = QtWidgets.QComboBox()
        self.font_menu.setStyleSheet(comboStyle)
        self.font_menu.setEditable(True)
        self.font_menu.setToolTip("Choose a font and style.")
        self.font_menu.currentIndexChanged.connect(self.fontChanged)
        self.actionsLayout.addWidget(self.font_menu)

        self.font_style_menu = QtWidgets.QComboBox()
        self.font_style_menu.setStyleSheet(comboStyle)
        self.font_style_menu.setToolTip("Choose a font and style.")
        self.font_style_menu.setEditable(True)
        self.font_style_menu.currentIndexChanged.connect(self.fontStyleChanged)
        self.actionsLayout.addWidget(self.font_style_menu)
        self.actionsLayout.addSpacing(50)
        
        self.mainLayout.addWidget(self.actionsFrame)
                
        self.textEditFrame = QtWidgets.QFrame(self)
        self.textEditLayout = QtWidgets.QHBoxLayout(self.textEditFrame)
        self.textEditFrame.setLayout(self.textEditLayout)
        
        self.textEdit = QtWidgets.QTextEdit(self)
        self.textEdit.setAcceptRichText(False)
        self.textEdit.setFixedHeight(dpiScale(100))
        self.textEdit.textChanged.connect(self.textChanged)
        
        self.textEditLayout.addWidget(self.textEdit)
        
        self.tokenMenuButton = cmds.symbolButton(image="arrowDown.png", ann="Tokens", height=48)
        self.tokenMenu = cmds.popupMenu( parent=self.tokenMenuButton, button=1, postMenuCommand=self.buildTokenPopupMenu)
        
        self.textEditLayout.addWidget(toQtObject(self.tokenMenuButton, QtWidgets.QWidget))        
        
        self.mainLayout.addWidget(self.textEditFrame)      
        
        
        self.lockUpdates = True
        self.initFontDictionary()
        self.loadFontList()
        self.loadStyleList()
        self.lockUpdates = False
        
        self.updateFont()
        self.updateTextValues()
        
    def buildTokenPopupMenu(self, menu, parent):
        cmds.popupMenu(self.tokenMenu, edit=True, deleteAllItems=True)
        for token in OVERLAY_TOKENS:
            cmds.menuItem(parent=self.tokenMenu, label=str(token), command=lambda args=None, x=token,a=self.nodeAttr("text"): self.addToken(x,a))
        cmds.menuItem(parent=self.tokenMenu, divider=True, dividerLabel="presets" )
        for token in OVERLAY_TOKEN_PRESETS:
            cmds.menuItem(parent=self.tokenMenu, label=str(token), command=lambda args=None, x=token,a=self.nodeAttr("text"): self.addToken(x,a))
    
    def addToken(self, token, nodeAttr):
        text = cmds.getAttr(nodeAttr)
        text += " {}".format(token)
        cmds.setAttr(nodeAttr, text, type="string")
    
    def textChanged(self):
        if self.lockUpdates: return
        plainText = self.textEdit.toPlainText()
        if len(plainText) == 0:
            plainText = " "
        self.preventSecondaryUpdate = True

        cmds.setAttr(self.nodeAttr('text'), plainText, typ='string')

    def updateTextValues(self):
        if self.preventSecondaryUpdate:
            self.preventSecondaryUpdate = False
            return
        text = cmds.getAttr(self.nodeAttr('text'))
        
        currentFont = self.font_menu.currentText()
        currentStyle = self.font_style_menu.currentText()
        fontDatabase = QtGui.QFontDatabase()
        font = fontDatabase.font(currentFont, currentStyle, dpiScale(EDITOR_FONT_SIZE))
        font.setPixelSize(dpiScale(EDITOR_FONT_SIZE))

        self.lockUpdates = True
        self.textEdit.setFont(font)
        self.textEdit.setPlainText(text)
        self.lockUpdates = False
        
    def fontChanged(self, index=None):
        if self.lockUpdates: return
        
        self.loadStyleList()

    def fontStyleChanged(self, index=None):
        if self.lockUpdates: return
        family = self.font_menu.currentText()
        style = self.font_style_menu.currentText()
        
        font_value = family
        if style:
            font_value += " " + style
        cmds.setAttr(self.nodeAttr('font'), font_value, typ='string')

        self.updateTextValues()
        
    def updateFont(self):
                
        font_value = cmds.getAttr(self.nodeAttr('font'))
        family = 'default'
        style = ''
        font_found = True
        if font_value != 'default':
            # loop the fint words to find if this font is in the font list
            font_value_split = font_value.split(' ')
            if len(font_value_split):
                f_am = ""
                for f in font_value_split:
                    if len(f_am):
                        f_am = "{} {}".format(f_am, f)
                    else:
                        f_am = f
                    if f_am in self._fonts:
                        family = f_am
                        style = font_value.replace(family, "").strip()
                        font_found = True
                        break
            
            # MTOA-1745 is the current font in the font list?
            if family not in self._fonts:
                cmds.warning("Font family \"{}\" not found resetting to default".format(family))
                font_found = False
            elif style not in  self._fonts[family]:
                cmds.warning("Font style \"{}\" not found for font family \"{}\" resetting to default".format(style, family))
                font_found = False
            
            if not font_found:
                cmds.setAttr(self.nodeAttr('font'), "default", typ='string')
                self.updateFont()
        
        for i in range(self.font_menu.count()):
            if family == self.font_menu.itemText(i):
                self.lockUpdates = True
                self.font_menu.setCurrentIndex(i)
                self.lockUpdates = False
                break
        
        self.lockUpdates = True
        self.loadStyleList()
        self.lockUpdates = False
        
        for i in range(self.font_style_menu.count()):
            if style == self.font_style_menu.itemText(i):
                self.lockUpdates = True
                self.font_style_menu.setCurrentIndex(i)
                self.lockUpdates = False
                break
        
        self.updateTextValues()
            
    def update(self, nodeName):
        self.nodeName = nodeName
        self._refreshAttributeCallbacks()
        
        self.updateFont()
        self.updateTextValues()

    def _refreshAttributeCallbacks(self):
        for attr in list(self._callbacks.keys()):
            info = self._callbacks[attr]
            if cmds.scriptJob(exists=info['jobId']):
                cmds.scriptJob(kill=info['jobId'])

            node = self.nodeName
            if not node or not cmds.objExists(node) or attr not in cmds.listAttr(node):
                info['jobId'] = -1
                continue

            self._callbacks[attr]['jobId'] = cmds.scriptJob(attributeChange=[self.nodeAttr(attr), info['funcName']])

    def createAttributeCallback(self, attr, func):
        info = {}
        info['funcName'] = func
        node = self.nodeName

        if not node or not cmds.objExists(node) or attr not in cmds.listAttr(node):
            info['jobId'] = -1
        else:
            info['jobId'] = cmds.scriptJob(attributeChange=[self.nodeAttr(attr), info['funcName']])

        self._callbacks[attr] = info
    
    def onClose(self):        
        for attr in list(self._callbacks.keys()):
            info = self._callbacks[attr]
            if cmds.scriptJob(exists=info['jobId']):
                cmds.scriptJob(kill=info['jobId'])

        self._callbacks = {}
        
class AEaiImagerOverlayTemplate(ShaderAETemplate):

    def setup(self):

        self.beginScrollLayout()

        currentWidget = cmds.setParent(query=True)
        self.ui = ImagerOverlayUI(parent=currentWidget, nodeName=self.nodeName, template=self)

        maya.mel.eval('AEdependNodeTemplate '+self.nodeName)

        self.addExtraControls()
        self.endScrollLayout()
        
        self.suppress('text')

class ImagerOverlayUI(ImagerBaseUI):
    
    def __init__(self, parent=None, nodeName=None, template=None):
        super(ImagerOverlayUI, self).__init__(parent, nodeName, template)
          
    def __currentWidget(self, pySideType=QtWidgets.QWidget):
        """Cast and return the current widget."""
        # Get the current widget Maya name.
        currentWidgetName = cmds.setParent(query=True)
        return toQtObject(currentWidgetName, pySideType)

    def createFontEditorWidget(self, nodeName):
        currentWidget = self.__currentWidget()
        node = nodeName.split('.')[0]
        self.fontEditorWidget = FontEditorWidget(currentWidget, node)
        currentWidget.layout().addWidget(self.fontEditorWidget)

    def updateFontEditorWidget(self, nodeName):
        if self.fontEditorWidget:
            node = nodeName.split('.')[0]
            self.fontEditorWidget.update(node)
        
    def setup(self):
        super(ImagerOverlayUI, self).setup()

        self.addSeparator()
        self.beginLayout("Main", collapse=False)
        self.addCustom("font", self.createFontEditorWidget , self.updateFontEditorWidget)
        self.addControl('fontSize', label="Font Size", annotation='', hideMapButton=True, changeCommand=self.updateFontSize)
        self.addControl('adjustFontSize', label="Adjust Font Size", annotation='')
        self.addControl('fontColor', label="Font Color", annotation='', hideMapButton=True)
        self.endLayout()

        self.beginLayout("Layout", collapse=False)
        self.addControl('valign', label='Vertical Alignment', annotation='')
        self.addControl('halign', label='Horizontal Alignment', annotation='')
        self.addControl('marginLeft', annotation='', hideMapButton=True)
        self.addControl('marginRight', annotation='', hideMapButton=True)
        self.addControl('marginTop', annotation='', hideMapButton=True)
        self.addControl('marginBottom', annotation='', hideMapButton=True)
        self.endLayout()
        
        self.beginLayout("Background", collapse=False)
        self.addControl('backgroundOpacity', label="Background Opacity", annotation='', hideMapButton=True)
        self.addControl('backgroundColor', label="Background Color", annotation='', hideMapButton=True)
        self.endLayout()
        
        self.beginLayout("Output", collapse=False)
        self.addControl('outputSuffix', annotation='')
        self.endLayout()
    
    def updateFontSize(self, *args):
        self.fontEditorWidget.updateTextValues()


registerImagerTemplate("aiImagerOverlay", ImagerOverlayUI)

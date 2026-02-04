from __future__ import print_function
import mtoa.core as core
from mtoa.core import createStandIn, createVolume
from mtoa.ui.ae.aiStandInTemplate import LoadStandInButtonPush
import mtoa.utils as mutils
import mtoa.melUtils as melUtils
import maya.cmds as cmds
import maya.mel
import mtoa.txManager
import mtoa.lightManager
import mtoa.renderToTexture
import mtoa.materialx
import mtoa.operators
import mtoa.denoise
import mtoa.licensing
import arnold as ai
import mtoa.convertShaders
import mtoa.convertOpenPBR
if not cmds.about(batch = True):
    from maya.app.renderSetup.lightEditor.views import editorUI
from maya.api import OpenMaya

import arnold
from uuid import getnode as get_mac
import os
import sys
if sys.version_info[0] < 3:
    from io import open

defaultFolder = ""
defaultOperatorsFolder = ""

_maya_version = mutils.getMayaVersion()

MTOA_DOWNLOAD_URL = 'https://manage.autodesk.com/products/ARNOL'
MTOA_RELEASENOTES_URL = 'https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_for_maya_{version}_html'
MTOA_HELP_URL = 'https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_for_maya_am_Arnold_for_Maya_User_Guide_html'

def doCreateStandInFile():
    node = createStandIn()
    LoadStandInButtonPush('{}.dso'.format(node))



def doExportStandIn(selected=True, fileFormat="ASS Export"):
    #Save the defaultType
    core.createOptions()
    optionVarName = 'defaultFileExportActiveType' if selected else 'defaultFileExportAllType'
    default = cmds.optionVar(q=optionVarName)
    defaultBounds = cmds.getAttr('defaultArnoldRenderOptions.outputAssBoundingBox')
    cmds.setAttr('defaultArnoldRenderOptions.outputAssBoundingBox', 1)
    try:
        #Change it to ASS
        cmds.optionVar(sv=(optionVarName, fileFormat))
        if selected:
            maya.mel.eval('ExportSelection')
        else:
            maya.mel.eval('Export')
    finally:
        cmds.optionVar(sv=(optionVarName, default))

    cmds.setAttr('defaultArnoldRenderOptions.outputAssBoundingBox', defaultBounds)

def doExportOptionsStandIn(selected=True):
    core.createOptions()
    optionVarName = 'defaultFileExportAllType' if selected else 'defaultFileExportActiveType'
    defaultBounds = cmds.getAttr('defaultArnoldRenderOptions.outputAssBoundingBox')
    cmds.setAttr('defaultArnoldRenderOptions.outputAssBoundingBox', 1)

    if selected:
        maya.mel.eval('ExportSelectionOptions')
        maya.mel.eval('$parent=`columnLayout -q -fpn "actionOptionsForm"`;setCurrentFileTypeOption ExportActive $parent "ASS Export"')
    else:
        maya.mel.eval('ExportOptions')
        maya.mel.eval('$parent=`columnLayout -q -fpn "actionOptionsForm"`;setCurrentFileTypeOption ExportAll $parent "ASS Export"')

    cmds.setAttr('defaultArnoldRenderOptions.outputAssBoundingBox', defaultBounds)

def doCreateCurveCollector():
    # Get selection and group the curves ?
    sls = cmds.ls(sl=True, et='transform')
    curveNode = mutils.createLocator('aiCurveCollector')

    if len(sls) > 0:
        for slsElem in sls:
            shs = cmds.listRelatives(slsElem, fullPath=True, type='nurbsCurve', allDescendents=True)
            if shs is None:
                continue
            if len(shs):
                for shsElem in shs:
                    sts = cmds.listRelatives(shsElem, fullPath=True, parent=True)
                    if len(sts) > 0:
                        cmds.parent(sts, curveNode[1])
                
    cmds.select(curveNode, replace=True)

def doCreateCustomShape(shapeName):
    shapeNode = mutils.createLocator(shapeName)
    cmds.select(shapeNode, replace=True)

def doCreateOperator(opName):
    opNode = cmds.createNode(opName)
    cmds.select(opNode, replace=True)

def doCreateOldMeshLight():
    sls = cmds.ls(sl=True, fullPath=True, et='transform')
    if len(sls) == 0:
        cmds.confirmDialog(title='Error', message='No transform is selected!', button='Ok')
        return
    shs = cmds.listRelatives(sls[0], fullPath=True, type='mesh')
    if shs is None:
        cmds.confirmDialog(title='Error', message='The selected transform has no meshes', button='Ok')
        return
    elif len(shs) == 0:
        cmds.confirmDialog(title='Error', message='The selected transform has no meshes', button='Ok')
        return
    cmds.setAttr('%s.aiTranslator' % shs[0], 'mesh_light', type='string')

def doCreatePhysicalSky(): 
    skydome = mutils.createLocator('aiSkyDomeLight', asLight=True)
    physicalSkyShader = cmds.createNode('aiPhysicalSky')
    cmds.connectAttr(physicalSkyShader+".outColor", skydome[0] + ".color")

def doCreateLightPortal():

    sls = cmds.ls(sl=False, et='aiSkyDomeLight')
    if len(sls) == 0:
        msg = "Light Portals need a "
        msg += "SkyDome light in the scene"

        result = cmds.confirmDialog(
            title='No SkyDome Light found',
            message=msg
            #button=['OK', 'Cancel'],
            #defaultButton='OK',
            #cancelButton='Cancel',
            #dismissString='Cancel'
            )

        return

    mutils.createLocator('aiLightPortal', asLight=True)

def updateAvailable():

    latestVersionNumber = cmds.arnoldPlugins(getLatestVersion=True)
    lv_split = [int(i) for i in latestVersionNumber.split('.') if i.isdigit()]
    
    currentVersionNumber = cmds.pluginInfo( 'mtoa', query=True, v=True)
    cv_split = [int(i) for i in currentVersionNumber.split('.') if i.isdigit()]
    
    max_num = max(len(lv_split), len(cv_split))
    for i in range(max_num):
        lv = 0
        if i < len(lv_split):
            lv = lv_split[i]
        
        cv = 0
        if i < len(cv_split):
            cv = cv_split[i]
        
        if lv > cv:
            return True, latestVersionNumber
        if cv > lv:
            return False, latestVersionNumber
    
    return False, latestVersionNumber


def arnoldAboutDialog():
    legaltext = ""
    
    pluginPath = os.path.dirname(os.path.dirname(cmds.pluginInfo( 'mtoa', query=True, path=True)))
    pluginPath = os.path.join(pluginPath,"scripts","mtoa","ui","AboutArnold.txt")

    newVersionAvailable, latestVersionNumber = updateAvailable()

    legaltext = arnold.AiGetCopyrightNotices(arnold.AI_COPYRIGHT_NOTICES_PLUGINS)
    arnoldAboutText = "MtoA " + cmds.pluginInfo( 'mtoa', query=True, version=True)
    arnoldBuildID = cmds.arnoldPlugins(getBuildID=True)
    mtoaBuildDate = cmds.arnoldPlugins(getBuildDate=True)
    if not '(Master)' in arnoldBuildID:
        arnoldAboutText += " - " + arnoldBuildID + " - " + mtoaBuildDate
    arnoldAboutText += "\nArnold Core : "+ai.AiGetVersionInfo()

    if (cmds.window("AboutArnold", ex=True)):
        cmds.deleteUI("AboutArnold")
    w = cmds.window("AboutArnold", title="About")
    cmds.window("AboutArnold", edit=True, width=520, height=280)
    form = cmds.formLayout("ArnoldAboutBoxLayout")

    attachControl_args = []
    attachForm_args = []

    arnoldLogo = cmds.image(image="arnold_small.png")
    arnoldAboutTitle =  cmds.text(label="Arnold for Maya")
    versionTopAttach = arnoldAboutTitle

    if (newVersionAvailable):
        
        newVersionLayout = cmds.frameLayout(collapsable=False, labelVisible=False)
        cmds.rowLayout(numberOfColumns=2)
        newVersionText = "New Mtoa Version " + latestVersionNumber + " is now available"
        newVersionInfo = cmds.text(align="left",label=newVersionText, font = "boldLabelFont",  hlc = (0.21, 0.64, 0.80) )

        newVersionButton = cmds.button(label='Click For More Info', c=lambda *args: cmds.launch(webPage= MTOA_RELEASENOTES_URL.format(version=latestVersionNumber.replace('.', ''))))

        cmds.setParent('..')
        cmds.setParent('..')

        attachControl_args += [(newVersionLayout, 'top', 5, arnoldAboutTitle),
                               (newVersionLayout, 'left', 5, arnoldLogo)]
        
        attachForm_args += [(newVersionLayout, 'right', 5)]

        versionTopAttach = newVersionLayout

    aboutMtoAText = cmds.scrollField(editable=False, wordWrap=True, font="plainLabelFont", height=50, text=arnoldAboutText)

    attachControl_args += [(aboutMtoAText, 'top', 5, versionTopAttach),
                          (aboutMtoAText, 'left', 5, arnoldLogo),
                          (arnoldAboutTitle, 'left', 5, arnoldLogo)
                          ]
    attachForm_args += [(arnoldLogo, 'top', 5),
                       (arnoldLogo, 'left', 5),
                       (arnoldAboutTitle, 'top', 5),
                       (arnoldAboutTitle, 'right', 5),
                       (aboutMtoAText, 'right', 5),                       
                      ]

    

    arnoldAboutLegal = cmds.scrollField(editable=False, wordWrap=True, font="plainLabelFont", height=200, text=legaltext)
    closeButton = cmds.button(label='OK', height=25, command= 'import maya.cmds as cmds;cmds.deleteUI(\"' + w + '\", window=True)')
    
    cmds.setParent( '..' )

    attachControl_args += [(arnoldAboutLegal, 'top', 5, aboutMtoAText),
                           (arnoldAboutLegal, 'left', 5, arnoldLogo),
                           (closeButton, 'left', 45, arnoldLogo),
                           (arnoldAboutLegal, 'bottom', 5, closeButton)]
    
    attachForm_args += [(closeButton, 'bottom', 5),
                       (closeButton, 'right', 50),
                       (arnoldAboutLegal, 'right', 5)]

    cmds.formLayout("ArnoldAboutBoxLayout", edit=True,
                    attachForm=attachForm_args,
                    attachControl=attachControl_args)

    cmds.showWindow(w)

def arnoldLicenseManager():
    mtoa.licensing.licenseManager()

def arnoldTxManager():
    core.createOptions()
    mtoa.txManager.show()
    

def arnoldUpdateTx():
    core.createOptions()
    cmds.arnoldUpdateTx()
    
def arnoldConvertDeprecated():
    mtoa.convertShaders.convertArnoldShaders()

def arnoldConvertOpenPBR(selection):
    mtoa.convertOpenPBR.convertStandardSurfaceToOpenPBR(selection)
    
def arnoldLightManager():
    if not cmds.about(batch = True):
        editorUI.createLightEditorWindow()

def arnoldBakeGeo():
    fileFilter = "USD File (*.usd *.usda *.usdc);;Obj File (*.obj);;ASS File (*.ass)"
    global defaultFolder
    if defaultFolder == "":
        defaultFolder = cmds.workspace(q=True,rd=True, fn=True)

    ret = cmds.fileDialog2(cap='Bake Selected Geometries', fm=0, ff=fileFilter, dir=defaultFolder)
    if ret is not None and len(ret):
        defaultFolder = ret[0]
        cmds.arnoldBakeGeo(f=defaultFolder)

def arnoldDenoise():
    win = mtoa.denoise.MtoANoice()
    win.create()    


def arnoldExportOperators():
    win = mtoa.operators.MtoAExportOperatorGraph()
    win.create()


def arnoldImportOperators():
    global defaultOperatorsFolder
    if defaultOperatorsFolder == "":
        defaultOperatorsFolder = cmds.workspace(q=True,rd=True, fn=True)

    objFilter = "ASS File (*.ass);; USD File (*.usd *.usda *.usdc)"
    ret = cmds.fileDialog2(cap='Import Operator Graph',okc='Select',fm=1,ff=objFilter,dir=defaultOperatorsFolder) or []
    if len(ret):
        defaultOperatorsFolder = ret[0]
        cmds.arnoldImportAss(f=ret[0],  mask=ai.AI_NODE_OPERATOR + ai.AI_NODE_SHADER)

def arnoldExportShaders():
    selection = cmds.ls(selection=True)
    if selection == None or len(selection) == 0:
        cmds.error("Export Shaders : No selection found")
        return
    global defaultFolder
    if defaultFolder == "":
        defaultFolder = cmds.workspace(q=True,rd=True, fn=True)
    objFilter = "ASS File (*.ass);; MaterialX File (*.mtlx);; USD File (*.usd *.usda *.usdc);;"
    
    ret = cmds.fileDialog2(cap='Select File',okc='Select',ff=objFilter,fm=0,dir=defaultFolder) or []
    if len(ret) > 0:
        if ret[0].split('.')[-1] == "mtlx":
            cmds.arnoldExportToMaterialX(filename=ret[0], mtl=True)
        else:    
            cmds.arnoldExportAss(filename = ret[0], selected=True, exportAllShadingGroups=True, mask = ai.AI_NODE_SHADER)

def arnoldImportShaders():
    global defaultOperatorsFolder
    if defaultOperatorsFolder == "":
        defaultOperatorsFolder = cmds.workspace(q=True,rd=True, fn=True)

    objFilter = "ASS File (*.ass);; AXF File (*.axf);; MaterialX File (*.mtlx);; USD File (*.usd *.usda *.usdc)"
    ret = cmds.fileDialog2(cap='Import Arnold Shaders',okc='Select',fm=1,ff=objFilter,dir=defaultOperatorsFolder) or []
    if len(ret):
        defaultOperatorsFolder = ret[0]
        cmds.arnoldImportAss(f=ret[0], mask=ai.AI_NODE_SHADER)

def arnoldReloadShaders():
    cmds.arnoldPlugins(reloadPlugins=True)

def arnoldExportMaterialx():
    selList = cmds.ls(sl=1)
    if (len(selList) == 0):
        cmds.confirmDialog( title='Export to MaterialX', message='No Geometry Selected', button=['Ok'], defaultButton='Ok', cancelButton='Ok', dismissString='Ok' )
        return False
    win = mtoa.materialx.MtoAExportToMaterialX()
    win.create()

def arnoldRenderToTexture():
    selList = cmds.ls(sl=1)
    if (len(selList) == 0):
        cmds.confirmDialog( title='Render To Texture', message='No Geometry Selected', button=['Ok'], defaultButton='Ok', cancelButton='Ok', dismissString='Ok' )
        return False

    win = mtoa.renderToTexture.MtoARenderToTexture()
    win.create()

def arnoldOpenMtoARenderView():
    cmds.arnoldRenderView(mode ="open")
    
def arnoldOpenMtoALogWindow():
    # cmds.arnoldRenderView(option = ("Logs", "1"))
    cmds.arnoldRenderView(log=True)

def arnoldMtoARenderView():
    # core.ACTIVE_CAMERA is not set, anything we could do here ?
    #if core.ACTIVE_CAMERA != None:
    #    cmds.arnoldRenderView(cam=core.ACTIVE_CAMERA)
    # so instead we're calling it without any argument
    cmds.arnoldRenderView()

def addRuntimeMenuItem(name, parent, command, label = '', rtcLabel = '', tearOff=False, optionBox=False, image='', annotation='', category='', keywords ='', tags=''):
    
    tags = 'Render;Arnold' if (tags == '') else 'Render;Arnold;{}'.format(tags)
    category = 'Menu items.Mainframe.Arnold' if (category == '') else 'Menu items.Mainframe.Arnold.{}'.format(category)
    rtcLabel = 'Arnold: {}'.format(label) if (rtcLabel == '') else rtcLabel

    if _maya_version < 2019:
        cmds.menuItem(name, label=label, parent=parent, c=command, tearOff=tearOff, optionBox=optionBox, image=image)
    else:
        if not cmds.runTimeCommand('cmd{}'.format(name), exists=True):
            cmds.runTimeCommand('cmd{}'.format(name), d=True, label=rtcLabel, annotation=annotation, category=category, keywords=keywords, tags=tags, command=command, image=image )
        cmds.menuItem(name, parent=parent, rtc='cmd{}'.format(name), label = label, sourceType= 'mel', optionBox=optionBox, tearOff=tearOff)

def createArnoldMenu():
    # Add an Arnold menu in Maya main window
    if not cmds.about(b=1):
        
        if _maya_version < 2017:
            cmds.menu('ArnoldMenu', label='Arnold', parent='MayaWindow', tearOff=True )
        else:
            cmds.menu('ArnoldMenu', label='Arnold', parent='MayaWindow', tearOff=True, version="2017" )

        addRuntimeMenuItem('ArnoldRender', label='Render', parent='ArnoldMenu', rtcLabel = 'Arnold: Render', image='RenderShelf.png', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldMtoARenderView()', keywords='arv;ipr', annotation ='Render with the Arnold RenderView')
        
        addRuntimeMenuItem('ArnoldMtoARenderView', label='Open Arnold RenderView', rtcLabel = 'Arnold: Open RenderView', parent='ArnoldMenu',  image='RenderViewShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldOpenMtoARenderView()', keywords='arv;ipr', annotation='Open the Arnold RenderView window')
        addRuntimeMenuItem('ArnoldMtoALogWindow', label='Open RenderView Logs', rtcLabel = 'Arnold: Open RenderView Logs', parent='ArnoldMenu',  image='RenderViewLogsShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldOpenMtoALogWindow()', keywords='arv;ipr', annotation='Open the Arnold RenderView log window')
        cmds.menuItem(parent='ArnoldMenu', divider=True)

        cmds.menuItem('ArnoldSceneExport', label='Scene Export', parent='ArnoldMenu', subMenu=True, tearOff=True)

        addRuntimeMenuItem('ArnoldExportAllStandIn', parent='ArnoldSceneExport', label='Export All to .ASS..', image='ExportStandinShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportStandIn(selected=False)', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the whole scene as a Standin .ass file')
        cmds.menuItem('ArnoldExportAllOptionsStandIn', parent='ArnoldSceneExport', optionBox=True,
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportOptionsStandIn(selected=False)')

        addRuntimeMenuItem('ArnoldAlembicExportAll', parent='ArnoldSceneExport', label='Export All to Alembic ..', image='AlembicShelf.png',
                    command='import mtoa.ui.exportalembic;mtoa.ui.exportalembic.exportAll()', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the whole scene as a Alembic .abc file')
        addRuntimeMenuItem('ArnoldUsdExportAll', parent='ArnoldSceneExport', label='Export All to USD ..', image='UsdShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportStandIn(selected=False, fileFormat="Arnold-USD")', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the whole scene as a USD file')
        cmds.menuItem(parent='ArnoldSceneExport', divider=True)
        addRuntimeMenuItem('ArnoldExportSelectedStandIn', parent='ArnoldSceneExport', label='Export Selection to .ASS..', image='ExportStandinShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportStandIn(selected=True)', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the selection as a Standin .ass file')
        cmds.menuItem('ArnoldExportSelectedOptionsStandIn', parent='ArnoldSceneExport', optionBox=True,
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportOptionsStandIn(selected=True)')

        addRuntimeMenuItem('ArnoldAlembicExportSelection', parent='ArnoldSceneExport', label='Export Selection to Alembic ..', image='AlembicShelf.png',
                    command='import mtoa.ui.exportalembic;mtoa.ui.exportalembic.exportSelected()', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the selection as a Alembic .abc file')
        addRuntimeMenuItem('ArnoldUsdExportSelection', parent='ArnoldSceneExport', label='Export Selection to USD ..', image='UsdShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doExportStandIn(selected=True, fileFormat="Arnold-USD")', category='StandIn', keywords='procedural;proxy;archive', annotation='Export the selection as a USD file')

        cmds.menuItem('ArnoldLights', label='Lights', parent='ArnoldMenu', subMenu=True, tearOff=True)
        
        addRuntimeMenuItem('ArnoldAreaLights', parent='ArnoldLights', label="Area Light",rtcLabel = 'Arnold: Create Area Light', image='AreaLightShelf.png',
                    command='import mtoa.utils;mtoa.utils.createLocator("aiAreaLight", asLight=True)', category='Lights', keywords='quad;softbox', annotation='Create an Arnold Area Light (Quad/Cylinder/Disk)')
        addRuntimeMenuItem('SkydomeLight', parent='ArnoldLights', label="Skydome Light", rtcLabel='Arnold: Create Skydome Light', image='SkydomeLightShelf.png',
                    command='import mtoa.utils;mtoa.utils.createLocator("aiSkyDomeLight", asLight=True)', category='Lights', keywords='ibl;hdr;dome;env', annotation='Create an Arnold Skydome Light for Environment/IBL lighting')
        addRuntimeMenuItem('ArnoldMeshLight', parent='ArnoldLights', label='Mesh Light', rtcLabel='Arnold: Create Mesh Light', image='MeshLightShelf.png',
                    command='import mtoa.utils;mtoa.utils.createMeshLight()', category='Lights', keywords='geo light;object light', annotation='Convert the selected Mesh to an Arnold Mesh Light')
        addRuntimeMenuItem('PhotometricLights', parent='ArnoldLights', label="Photometric Light", rtcLabel="Arnold: Create Photometric Light", image='PhotometricLightShelf.png', keywords='ies;physical light;light map;practical light',
                    command='import mtoa.utils;mtoa.utils.createLocator("aiPhotometricLight", asLight=True)', category='Lights', annotation='Create an Arnold Photometric Light to load IES files')
        addRuntimeMenuItem('LightPortal', parent='ArnoldLights', label="Light Portal", rtcLabel="Arnold: Create Light Portal", image='LightPortalShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreateLightPortal()', keywords='hdr;ibl;env;dome', annotation='Portals can optimize Skydomes interior lighting', category='Lights')
        addRuntimeMenuItem('PhysicalSky', parent='ArnoldLights', label="Physical Sky", rtcLabel="Arnold: Create Physical Sky", image='PhysicalSkyShelf.png', keywords='sun;sky;env;dome;ibl',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreatePhysicalSky()', category='Lights', annotation='Create an Arnold Skydome w/ Physical Sky illumination')
        
        cmds.menuItem('ArnoldShaders', label='Shaders', parent='ArnoldMenu', subMenu=True, tearOff=True)
        addRuntimeMenuItem('ArnoldExportShaders', label='Export Selected Shaders', parent='ArnoldShaders', keywords='shader',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldExportShaders()', category="Shaders", annotation='Export the selected shaders to a .ass file')
        addRuntimeMenuItem('ArnoldImportShaders', label='Import Arnold Shaders', parent='ArnoldShaders', keywords='shader',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldImportShaders()', category="Shaders", annotation='Import a shader library from a .ass file')
        addRuntimeMenuItem('ArnoldReloadShaders', label='Reload Shaders', parent='ArnoldShaders', keywords='shader',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldReloadShaders()', category="Shaders", annotation='New shaders updates (e.g. OSL code) will reload')
        cmds.menuItem(parent='ArnoldShaders', divider=True)
        cmds.menuItem('ArnoldConvertShaders', label='Convert Legacy Shaders to Arnold', parent='ArnoldShaders',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldConvertDeprecated()')
        cmds.menuItem('ArnoldConvertAllOpenPBR', label='Convert All Standard Surface to OpenPBR Surface', parent='ArnoldShaders',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldConvertOpenPBR(False)')
        cmds.menuItem('ArnoldConvertSelectedOpenPBR', label='Convert Selected Standard Surface to OpenPBR Surface', parent='ArnoldShaders',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldConvertOpenPBR(True)')
        
        customShapes = cmds.arnoldPlugins(listCustomShapes=True)
        if customShapes and len(customShapes) > 0:
            cmds.menuItem('ArnoldCustomShapes', label='Custom Shapes', parent='ArnoldMenu', subMenu=True, tearOff=True)
            for customShape in customShapes:
                addRuntimeMenuItem(customShape, parent='ArnoldCustomShapes', label=customShape, rtcLabel='Arnold: Create {} Shape'.format(customShape),
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreateCustomShape("{}")'.format(customShape), category='Custom Shapes')

        operators = cmds.arnoldPlugins(listOperators=True)
        if operators and len(operators) > 0:
            cmds.menuItem('ArnoldOperators', label='Operators', parent='ArnoldMenu', subMenu=True, tearOff=True)
            addRuntimeMenuItem('ArnoldExportOperators', label='Export Operator Graph', parent='ArnoldOperators', keywords='operator',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldExportOperators()', category="Operators", annotation='Export an operator graph to a .ass file')
            addRuntimeMenuItem('ArnoldImportOperators', label='Import Operator Graph', parent='ArnoldOperators', keywords='operator',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldImportOperators()', category="Operators", annotation='Import an operator graph from a .ass file')
            cmds.menuItem(parent='ArnoldOperators', divider=True)
            for operator in operators:
                addRuntimeMenuItem(operator, parent='ArnoldOperators', label=operator, rtcLabel='Arnold: Create {} Operator'.format(operator),
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreateOperator("{}")'.format(operator), category = 'Operators')
        
        addRuntimeMenuItem('ArnoldCreateStandIn', parent='ArnoldMenu', label="StandIn", image='StandinShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.createStandIn()', category='StandIn', keywords='procedural;proxy;archive;import', annotation='Create a StandIn to load a .ass file')
        addRuntimeMenuItem('ArnoldCreateStandInFile', parent='ArnoldMenu', optionBox=True,  
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreateStandInFile()', rtcLabel='Arnold: Create StandIn from File', category='StandIn', keywords='procedural;proxy;archive;import', annotation='Create a StandIn to load a .ass file')

        addRuntimeMenuItem('CurveCollector', label='Curve Collector', rtcLabel='Arnold: Create Curve Collector', parent='ArnoldMenu', image='CurveCollectorShelf.png',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.doCreateCurveCollector()', annotation="Group the selected curves in an Arnold Curve Collector")
        addRuntimeMenuItem('ArnoldVolume', label='Volume', rtcLabel='Arnold: Create Volume', parent='ArnoldMenu', image='VolumeShelf.png', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.createVolume()', keywords='vdb;openvdb', annotation="Create an Arnold Volume node to load a VDB file")
                    
        cmds.menuItem('ArnoldFlush', label='Flush Caches', parent='ArnoldMenu', subMenu=True, tearOff=True)
        addRuntimeMenuItem('ArnoldFlushTexture', parent='ArnoldFlush', label="Textures", rtcLabel='Arnold: Flush Texture Cache', image='FlushTextureShelf.png', 
                    command='import maya.cmds;maya.cmds.arnoldFlushCache(textures=True)', category="Flush Caches")
        addRuntimeMenuItem('ArnoldFlushSelectedTextures', parent='ArnoldFlush', label="Selected Textures", rtcLabel = 'Arnold: Flush selected textures', image='FlushTextureShelf.png', 
                    command='import maya.cmds;maya.cmds.arnoldFlushCache(selected_textures=True)', category="Flush Caches")
        addRuntimeMenuItem('ArnoldFlushBackground', parent='ArnoldFlush', label="Skydome Lights", rtcLabel = 'Arnold: Flush Skydome Cache', image='FlushBackgroundShelf.png',
                    command='import maya.cmds;maya.cmds.arnoldFlushCache(skydome=True)', category="Flush Caches")
        addRuntimeMenuItem('ArnoldFlushQuads', parent='ArnoldFlush', label="Quad Lights", rtcLabel='Arnold: Flush Area Lights Cache', image='FlushQuadLightShelf.png',
                    command='import maya.cmds; maya.cmds.arnoldFlushCache(quads=True)', category="Flush Caches")
        addRuntimeMenuItem('ArnoldFlushAll', parent='ArnoldFlush', label="All", rtcLabel='Arnold: Flush All Caches', image='FlushAllCachesShelf.png',
                    command='import maya.cmds; maya.cmds.arnoldFlushCache(flushall=True)', category="Flush Caches")
                    
        cmds.menuItem('ArnoldUtilities', label='Utilities', parent='ArnoldMenu', subMenu=True, tearOff=True)
        addRuntimeMenuItem('ArnoldDenoise', label='Arnold Denoiser (noice)', parent='ArnoldUtilities', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldDenoise()', category="Utilities", keywords='noice;denoising', annotation="Denoise an image or a sequence using the Arnold denoise \"noice\"")
        addRuntimeMenuItem('ArnoldBakeGeo', label='Bake Selected Geometry', parent='ArnoldUtilities', image='BakeGeometryShelf.png', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldBakeGeo()', category="Utilities", keywords='baking', annotation='Bake the selected geometry to OBJ (w/ subdivision and displacement)')
        addRuntimeMenuItem('ArnoldRenderToTexture', label='Render Selection To Texture', parent='ArnoldUtilities', image='RenderToTextureShelf.png', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldRenderToTexture()', category="Utilities", keywords='bake;baking', annotation="Shade the selected shape and bake it on a UV texture")
        addRuntimeMenuItem('ArnoldTxManager', label='TX Manager', parent='ArnoldUtilities', image='TXManagerShelf.png', keywords='textures;convert;optimize',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldTxManager()', category="Utilities", annotation='Open the Arnold TX Manager')
        addRuntimeMenuItem('ArnoldUpdateTx', label='Update TX Files', parent='ArnoldUtilities',  image='UpdateTxShelf.png', keywords='textures',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldUpdateTx()', category="Utilities", annotation="Convert / Updates all textures to TX for Arnold rendering")
        cmds.menuItem('ArnoldLightManager', label='Light Editor', parent='ArnoldUtilities', image='LightManagerShelf.png', 
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldLightManager()')
        addRuntimeMenuItem('ArnoldExportSelectedToMaterialx', label='Export Selection to MaterialX', parent='ArnoldUtilities', keywords='materialx',
                    command='import mtoa.ui.arnoldmenu;mtoa.ui.arnoldmenu.arnoldExportMaterialx()', category="Utilities", annotation='Export the selected shading trees to .mtlx files')
        cmds.menuItem('ArnoldLicensingMenu', label='Licensing', parent='ArnoldMenu',
                    subMenu=True, tearOff=True)
        cmds.menuItem('ArnoldLicenseManager', label='License Manager', parent='ArnoldLicensingMenu',
                    c=lambda *args: arnoldLicenseManager())
        cmds.menuItem('ArnoldLicensingHelp',  label='Licensing Help', parent='ArnoldLicensingMenu', 
                    c=lambda *args: cmds.launch(webPage='https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_user_guide_arnold_setup_ac_licensing_home_html'))
        cmds.menuItem('ArnoldSuscribe',  label='Purchase Subscription', parent='ArnoldLicensingMenu', 
                    c=lambda *args: cmds.launch(webPage='https://www.autodesk.com/products/arnold/subscribe/'))
        

        cmds.menuItem('ArnoldHelpMenu', label='Help', parent='ArnoldMenu', 
                    subMenu=True, tearOff=True)

        cmds.menuItem('ArnoldUserGuide', label='User Guide', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_for_maya_am_Arnold_for_Maya_User_Guide_html'))

        cmds.menuItem('ArnoldTutorials', label='Tutorials', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_for_maya_tutorials_html'))

        cmds.menuItem('ArnoldCommunity', label='Arnold Community', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://area.autodesk.com/community/groups/arnold'))

        cmds.menuItem('ArnoldForum', label='Arnold for Maya Forum', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://forums.autodesk.com/t5/arnold-for-maya-forum/bd-p/maxtoa-forum'))

        cmds.menuItem('ArnoldLearningScenes', label='Learning Scenes', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://help.autodesk.com/view/ARNOL/ENU/?guid=arnold_for_maya_tutorials_am_Learning_Scenes_html'))

        cmds.menuItem(divider=1, parent='ArnoldHelpMenu')

        cmds.menuItem('ArnoldWebsite', label='Arnold Renderer Website', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://www.autodesk.com/products/arnold'))        

        cmds.menuItem('ArnoldSupportBlog', label='Support Blog', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://arnoldsupport.com/'))

#        cmds.menuItem('ArnoldLicensing', label='Licensing', parent='ArnoldHelpMenu',
#                    c=lambda *args: arnoldLicenseDialog())

        cmds.menuItem(divider=1, parent='ArnoldHelpMenu')

        cmds.menuItem('ArnoldDeveloperGuide', label='Developer Guide', parent='ArnoldHelpMenu',
                    c=lambda *args: cmds.launch(webPage='https://help.autodesk.com/view/ARNOL/ENU/?guid=Arnold_API_REF_arnold_ref_index_html'))
        
        currentVersionNumber = cmds.pluginInfo( 'mtoa', query=True, v=True)
        cmds.menuItem('MtoAReleaseNotes', label='Release Notes', parent='ArnoldHelpMenu',
        c=lambda *args: cmds.launch(webPage= MTOA_RELEASENOTES_URL.format(version=currentVersionNumber.replace('.', ''))))
                    
        cmds.menuItem('ArnoldAbout', label='About', parent='ArnoldMenu', image ='menuIconHelp.png',
                    c=lambda *args: arnoldAboutDialog())
        cmds.menuItem(divider=1, parent='ArnoldMenu')

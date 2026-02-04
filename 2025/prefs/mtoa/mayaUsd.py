
## we want to add this directory to the path so we can use the extra xgenArnoldUI  files
from pxr import Usd, UsdShade, UsdUtils, Tf, Vt
import maya.cmds as cmds
import mayaUsd.lib as mayaUsdLib
import maya.api.OpenMaya as OpenMaya
import mtoa.core
import arnold as ai
import mtoa.utils as mtoaUtils
import ctypes
import os
import maya.OpenMayaUI as mui
import json

try:
    from shiboken2 import wrapInstance
    import PySide2.QtWidgets as QtW
    import PySide2.QtGui as QtG
except Exception:
    from shiboken6 import wrapInstance
    import PySide6.QtWidgets as QtW
    import PySide6.QtGui as QtG


### Python scripts for mayaUsd exports
global _usdToMayaNodes
_usdToMayaNodes = {}

global _usdToMayaAttrs
_usdToMayaAttrs = {}

global _initContext
_initContext = False

global _registeredNodes
_registeredNodes = []

global _registeredShaders
_registeredShaders = []

global _optionsNode
_optionsNode = None

global _tmpOptions
_tmpOptions = None

global _nodesQueue
_nodesQueue = []

global _usdNodesQueue
_usdNodesQueue = []

global _ignoredDagNodes
_ignoredDagNodes = ['areaLight',
                        'camera',
                        'directionalLight',
                        'instancer',
                        'mesh',
                        'nParticle',
                        'nurbsCurve',
                        'nurbsSurface',
                        'particle',
                        'pointLight',
                        'spotLight',
                        'stereoRigCamera',
                        'ufeProxyCameraShape',
                        'mayaUsdProxyShape',
                        'bifrostShape',
                        'bifShape',
                        'bifrostGraphShape']

global _supportArnoldContext
_supportArnoldContext = Usd.GetVersion() >= (0, 21, 11)

global _arnoldExportOptionVar
_arnoldExportOptionVar = 'ArnoldExportPluginOptionVar'

_exportRenderSettingToken = 'exportRenderSettings'
_exportRenderSettingSelectionToken = 'exportRenderSettingsSelection'

global _arnoldExportSettings
_arnoldExportSettings = {
    _exportRenderSettingToken: True,
    _exportRenderSettingSelectionToken:False,
}

# use MEL pluginInfo to get the MayUSD plugin version
def MayaUsdVersionInfo():
    mayaUSDVersion = cmds.pluginInfo("mayaUsdPlugin", q=True, v=True).split('.')
    mayaUSDMajorVersion, mayaUSDMinorVersion, mayaUSDPatchVersion = [int(v) for v in mayaUSDVersion]
    return mayaUSDMajorVersion, mayaUSDMinorVersion, mayaUSDPatchVersion

MayaUSDMajorVersion, MayaUSDMinorVersion, MayaUSDPatchVersion = MayaUsdVersionInfo()
MayaUSDVersionNumber = MayaUSDMajorVersion*10000 + MayaUSDMinorVersion * 100 + MayaUSDPatchVersion

# Create a temporary options node needed for export
def InitOptionsNode():
    global _optionsNode
    if _optionsNode:
        # the options node already exists, nothing to do
        return

    # store a list of maya Objects to be exported
    global _nodesQueue
    _nodesQueue = []

    try:
        # Here we want to create a new "options" node, inheriting from the default one,
        # so that we can override its attributes. It's a bit hacky, but for now it's
        # a simple way to get this to work : We're creating a new aiOptions node, and while 
        # looping over all of its attributes we're connecting them to the corresponding ones
        # in defaultArnoldRenderOptions. This way we can provide this new options node to 
        # "arnoldScene" and the export will be done with this new node. Once the export is
        # finished, we can delete this temporary node.
        mtoa.core.createOptions()
        _optionsNode = cmds.createNode('aiOptions', name='tmpArnoldMayaUsdOptions')

        attrs = cmds.listAttr("defaultArnoldRenderOptions", hd=True, iu=True, c=True) or []
        allAttrs = cmds.listAttr("defaultArnoldRenderOptions", iu=True, c=True) or[]
        
        attrExcludeList = ['exportMayaUsd','exportFullPaths','exportSeparator', 
            'exportDagName', 'exportPrefix', 'message', 
            'errorColorBadTextureR', 'errorColorBadTextureG', 'errorColorBadTextureB', 
            'errorColorBadPixelR', 'errorColorBadPixelG', 'errorColorBadPixelB', 
            'motion_blur_enable', 'drivers', 'ARV_options']
        attrCopyList = ['GI_glossy_samples', 'GI_refraction_samples', 'textureDiffuseBlur', 'textureSpecularBlur']
        for attr in allAttrs:
            if attr in attrExcludeList:
                continue
            try:
                if attr in attrCopyList:
                    # for certain attributes, we want to copy the value instead of connecting it
                    cmds.setAttr('{}.{}'.format(_optionsNode, attr),cmds.getAttr('defaultArnoldRenderOptions.{}'.format(attr)))
                elif attr in attrs:
                    cmds.connectAttr('defaultArnoldRenderOptions.{}'.format(attr), '{}.{}'.format(_optionsNode, attr))                    
                else:
                    ii = 0
                    while True:
                        attrIndex = 'defaultArnoldRenderOptions.{}[{}]'.format(attr, ii)
                        if not cmds.objExists(attrIndex):
                            break
                        conns = cmds.listConnections(attrIndex, d=False, s=True ) or []
                        if len(conns) == 0:
                            break
                        cmds.connectAttr('{}.message'.format(conns[0]), '{}.{}[{}]'.format(_optionsNode, attr, ii))
                        ii = ii + 1
                    if ii == 0:
                        conns = cmds.listConnections('defaultArnoldRenderOptions.{}'.format(attr), d=False, s=True ) or []
                        if len(conns) > 0:
                            cmds.connectAttr('{}.message'.format(conns[0]), '{}.{}'.format(_optionsNode, attr))
                        
            except RuntimeError as err:
                print(err)
                pass
        cmds.setAttr('{}.exportMayaUsd'.format(_optionsNode), 1)
        cmds.setAttr('{}.motion_blur_enable'.format(_optionsNode),0)
    except RuntimeError as err:
        print(err)

# Exported the input node to Arnold, calling the arnoldScene command
def ExportNodesToArnold(nodeNames, parentScope, mergeTransformAndShape, usdName = None, selection = False):
    global _optionsNode
    try:
        if _optionsNode and len(_optionsNode) > 0:
            exportDag = 1 if mergeTransformAndShape else 0
            # Ensure we set properly the options attributes exportDagName and exportPrefix,
            # to be consistent with the mayaUsd settings
            cmds.setAttr('{}.exportDagName'.format(_optionsNode), exportDag)
            if parentScope and len(parentScope) > 0:
                cmds.setAttr('{}.exportPrefix'.format(_optionsNode), parentScope,type='string')

        # call arnoldScene with a specific options node, which will be used for export
        return cmds.arnoldScene(nodeNames, mode='convert_selected_mayausd' if selection else 'convert_mayausd', options = _optionsNode, usd_name=usdName or '')
        
    except RuntimeError as err:
        print(err)


# Convert the arnold node/attribute names to their Maya counterpart,
# where e.g. standard_surface becomes aiStandardSurface
def MakeCamelCase(inputName, prefix= True):
   
    name = []
    capitalize = False
   
    if prefix:
      name = ['a', 'i']
      capitalize = True;
   
    nameList = list(inputName)

    for i in range(len(inputName)):
        c = inputName[i]
        if c == '_':
            capitalize = True
        else:
            if capitalize:
                name.append(c.upper())
            else:
                name.append(c)
                        
            capitalize = False
    return ''.join(name)

# Find in which classification a shader must be created.
# This function will return a list of 3 booleans that will
# control the shadingNode command arguments [asShader, asTexture, asUtility]
def GetShaderClassification(mayaShader):
    classifications = cmds.getClassification(mayaShader)
    shaderClassification = ['rendernode/arnold/shader', 'shader']
    textureClassification = ['rendernode/arnold/texture', 'texture']
    utilityClassification = ['rendernode/arnold/utility', 'utility']

    for classification in classifications:
        clElems = classification.split(':')
        for clElem in clElems:
            for shadCl in shaderClassification:
                if clElem.startswith(shadCl):
                    return [True, False, False]

            for texCl in textureClassification:
                if clElem.startswith(texCl):
                    return [False, True, False]

            for utilCl in utilityClassification:
                if clElem.startswith(utilCl):
                    return [False, False, True]

    return [True, False, False]


if _supportArnoldContext:
    # Translator for Arnold DAG nodes (lights, procedurals, etc...)
    class ArnoldDagWriter(mayaUsdLib.PrimWriter):
        
        def __init__(self, *args, **kwargs):
            try:
                InitOptionsNode()
                super(ArnoldDagWriter, self).__init__(*args, **kwargs)
                if not self.GetDagPath().isValid():
                    print("Invalid DagPath '{}'\n".format(self.GetDagPath()))
                    return
                
                # We need to define a dummy USD primitive with that path
                # so that we can do SetUsdPrim and let mayaUSD know 
                # that this primitive exists. Otherwise it will be skipped
                # during ExportFrame and we won't get animated parameters (MTOA-1815)
                stage = self.GetUsdStage()
                prim = stage.DefinePrim(self.GetUsdPath())
                self._SetUsdPrim(prim)    

                # Call Write with the default time
                self.Write(Usd.TimeCode.Default())
                
            except RuntimeError as err:
                print(err)
            
        # Write the given frame to USD
        def Write(self, usdTime):
            try:
                global _nodesQueue            
                if not usdTime:
                    usdTime = Usd.TimeCode.Default()

                depNodeFn = OpenMaya.MFnDependencyNode(self.GetMayaObject())
                nodeName = depNodeFn.name()

                # Add this node to the queue
                _nodesQueue.append(nodeName)
                # call parent function so that mayaUsd can author the transform attributes
                super(ArnoldDagWriter, self).Write(usdTime)
                
            except RuntimeError as err:
                print(err)

    # API Adaptors are custom translators called on top of builtin translators.
    # This way, we can add arnold attributes on top of a primitive that was 
    # exported by MayaUsd. We need this for meshes, maya lights, etc..
    class ArnoldSchemaAdaptor(mayaUsdLib.SchemaApiAdaptor):
        def __init__(self, *args, **kwargs):
            super(ArnoldSchemaAdaptor, self).__init__(*args, **kwargs)
            InitOptionsNode()

        def CanAdapt(self):
            return True

        def CanAdaptForExport(self, jobArgs):
            return True
     
        def CopyToPrim(self, prim, usdTime, valueWriter):
            try:
                global _usdNodesQueue
                nodeName = ''
                if self.mayaObject.hasFn(OpenMaya.MFn.kDagNode):
                    dagPath = OpenMaya.MDagPath.getAPathTo(self.mayaObject)
                    nodeName = dagPath.fullPathName()
         
                if len(nodeName) == 0:
                    depNodeFn = OpenMaya.MFnDependencyNode(self.mayaObject)
                    nodeName = depNodeFn.name()
            
                # Append this node to the queue. Here, this node was already exported 
                # to Usd by MayaUsd, so we need to ensure the arnold node names have 
                # the exact same name as the one authored by MayaUsd. In this case
                # we store the output primitive path as a second element in the list
                _usdNodesQueue.append([nodeName, prim.GetPath().pathString, prim.GetTypeName()])
            except RuntimeError as err:
                print(err)   
            return True

    # During MayaUsd Exports, the Chaser will be invoked after all other nodes were translated, for each frame.
    # Here we will process the export of all the nodes that were queued
    class ArnoldUsdChaser(mayaUsdLib.ExportChaser):
        def __init__(self, *args, **kwargs):
            super(ArnoldUsdChaser, self).__init__(*args, **kwargs)
            self.valid = True
            try:
                # chaser context
                ctx = args[0]
                # Store the UsdStage that mayaUsd is authoring
                self.stage = ctx.GetStage()
                jobArgs = ctx.GetJobArgs()
                
                # isDuplicating means that we're selecting a maya node to duplicate it
                # in a given usd stage
                self.isDuplicating = False
                if hasattr(jobArgs, 'isDuplicating'):
                    self.isDuplicating = jobArgs.isDuplicating

                self.exportMeshes = True
                self.exportMaterials = True
                if hasattr(jobArgs, 'exportMeshes'):
                    self.exportMeshes = jobArgs.exportMeshes

                if hasattr(jobArgs, 'exportMaterials'):
                    self.exportMaterials = jobArgs.exportMaterials

                # Store the parent scope used by mayaUsd
                self.parentScope = str(jobArgs.parentScope) or ''
                if len(self.parentScope) > 0:
                    self.parentScope += '/'

                self.defaultPrim = None
                if hasattr(jobArgs, 'defaultPrim') and jobArgs.defaultPrim != 'None':
                    self.defaultPrim = jobArgs.defaultPrim

                # Should transform and shape nodes be merged
                self.mergeTransformAndShape = jobArgs.mergeTransformAndShape
                if hasattr(jobArgs, 'exportSelected'):
                    self.exportSelected = jobArgs.exportSelected
                else:
                    self.exportSelected = False

                # Special case if we're exporting shaders without meshes
                if self.exportMaterials and not self.exportMeshes:
                    global _usdNodesQueue
                    # If meshes are disabled, then we didn't go through our DagWriters,
                    # so we didn't append the meshes to our _usdNodesQueue list.
                    # Here we try to force all meshes to be in that list, so that it 
                    # triggers the export to arnold of the assigned shading trees.
                    # When we'll convert this to USD, the mask will skip the meshes 
                    # and only add the shaders to the usd stage (MTOA-2082)
                    if self.exportSelected:
                        # This is a selection export, so we get the current maya selection
                        # to replicate the same list that mayaUSD received
                        objList = cmds.ls(sl=True,dag=True, long=True, allPaths=True) or []
                    else:
                        # This is an "export all", so we must consider all dag nodes in the scene
                        objList = cmds.ls(dag=True, long=True, allPaths=True) or []

                    # append all these objects to the usd nodes queue
                    for obj in objList:
                        _usdNodesQueue.append([obj, None, None])
                        
                # Store this usdStage in a cache that will be used in our C++ 
                # code that calls ArnoldUsdWriter to convert the Arnold 
                # scene to USD
                stageCache = UsdUtils.StageCache.Get()
                if stageCache:
                    stageCache.Insert(self.stage)
                    # store the cache ID that will be used to retrieve this usdStage
                    self.stageId = stageCache.GetId(self.stage)
                
                self.prevExportedNodes = []
                # if we're duplicating to USD we'll need to register all the primitives
                # that need to be exported. So we first traverse the usd stage to get
                # the list of primitives that were already exported by mayaUSD.
                # We'll use it to identify the new primitives added by Arnold, which we'll 
                # want to be taken into account (MTOA-2111)
                if self.isDuplicating:
                    for prim in self.stage.Traverse():
                        self.prevExportedNodes.append(prim.GetPath())

                # Ensure the options node is initialized
                InitOptionsNode()
                loadSettings()
                
            except RuntimeError as err:
                print(err)
                ai.AiMsgError(err);
                self.valid = False
                
        def ExportDefault(self):
            # Export the default time first
            if not self.valid:
                return
            
            OpenMaya.MGlobal.displayInfo('Exporting Arnold data to USD...')
            return self.ExportFrame(Usd.TimeCode.Default())
            
        def ExportFrame(self, frame):
            # Export a given frame
            if not self.valid:
                return
            
            global _nodesQueue
            global _usdNodesQueue
            global _optionsNode
            try:
                exportOptions = _optionsNode or 'defaultArnoldRenderOptions'
                # we want to add the arnold render options to the list of nodes to export,
                # but only if we're doing Export All (MTOA-1658)
                if not self.exportSelected:
                    ExportNodesToArnold(exportOptions, self.parentScope, self.mergeTransformAndShape, None, False)
                
                motionEnable = cmds.getAttr('defaultArnoldRenderOptions.motion_blur_enable') and exportOptions != 'defaultArnoldRenderOptions'
                # loop through all nodes that were added to the queue and convert each of them 
                # to Arnold. Note that we could call arnoldScene only once with all the nodes at once
                # but for now we're doing this to ensure we rename properly each node if needed
                for node in _usdNodesQueue:
                    # export the queued maya node to arnold
                    ExportNodesToArnold([node[0]], self.parentScope, self.mergeTransformAndShape, node[1], self.exportSelected) or []
                    
                    # We have disabled motion blur, but we'd want the cameras to have the right shutter
                    if motionEnable and node[2] == 'Camera':
                        camNode = ai.AiNodeLookUpByName(None, node[1]) if node[1] else None
                        if camNode:
                            rangeType = cmds.getAttr('defaultArnoldRenderOptions.range_type')
                            motionStart = cmds.getAttr('defaultArnoldRenderOptions.motion_start')
                            motionEnd = cmds.getAttr('defaultArnoldRenderOptions.motion_end')
                            motionFrames = cmds.getAttr('defaultArnoldRenderOptions.motion_frames')
                            if rangeType == 0:
                                motionStart = 0
                                motionEnd = motionFrames
                            elif rangeType == 1:
                                motionStart = - 0.5 * motionFrames
                                motionEnd = 0.5 * motionFrames
                            elif rangeType == 2:
                                motionStart = -motionFrames
                                motionEnd = 0
                                                        
                            ai.AiNodeSetFlt(camNode, 'shutter_start', motionStart)
                            ai.AiNodeSetFlt(camNode, 'shutter_end', motionEnd)                            
                    
                if len(_nodesQueue) > 0:
                    ExportNodesToArnold(_nodesQueue, self.parentScope, self.mergeTransformAndShape, None, self.exportSelected)

                mask = ai.AI_NODE_ALL
                exportRenderSettings = _arnoldExportSettings[_exportRenderSettingSelectionToken] if self.exportSelected else _arnoldExportSettings[_exportRenderSettingToken]
                # if we're running "Duplicate to USD" we don't want to include any render setting
                if self.isDuplicating:
                    exportRenderSettings = False

                if not self.exportMeshes:
                    mask = mask & ~ai.AI_NODE_SHAPE

                if not self.exportMaterials:
                    mask = mask & ~ai.AI_NODE_SHADER

                if not exportRenderSettings:
                    # if we're doing Export Selected, we don't want to include the render settings
                    mask = mask & ~ai.AI_NODE_OPTIONS & ~ai.AI_NODE_DRIVER & ~ai.AI_NODE_FILTER & ~ai.AI_NODE_IMAGER
                
                # Call arnoldWriteUsd with a usd_cache argument, that will convert the current arnold universe to USD.
                # If needed, add an argument for the frame to be authored, so that it shows as time samples in USD
                if frame.IsDefault():
                    cmds.arnoldWriteUsd(cacheId = self.stageId.ToLongInt(), mask = mask, defaultPrim = self.defaultPrim)
                else:
                    cmds.arnoldWriteUsd(cacheId = self.stageId.ToLongInt(), frame = frame.GetValue(), mask = mask, defaultPrim = self.defaultPrim)

                # Clear the nodes from the queue
                _nodesQueue = []
                _usdNodesQueue = []
                # Destroy the Arnold universe, we might create a fresh new one for another frame
                cmds.arnoldScene(mode='destroy')

            except RuntimeError as err:
                print(err)
            
            return True

        # Function called after all frames were exported.
        # Here we want to clear all the data that was stored for export
        def PostExport(self):
            '''
            if not self.valid:
                return
            '''
            
            if self.isDuplicating:
                # We're duplicating to USD, so we must register all the "extra prims".
                # To do that, we traverse the usd stage and check which were the nodes added by our chaser
                nodesList = []
                for prim in self.stage.Traverse():
                    primPath = prim.GetPath()
            
                    if primPath not in self.prevExportedNodes:
                        nodesList.append(prim.GetPath())

                if len(nodesList) > 0:
                    self.RegisterExtraPrimsPaths(nodesList)
            
            global _optionsNode
            try:
                if _optionsNode:
                    # Delete the temporary options node that we created
                    cmds.delete(_optionsNode)
                    _optionsNode = None

                if self.stageId:
                    # Remove the usdStage from the stageCache
                    stageCache = UsdUtils.StageCache.Get()
                    if stageCache:
                        stageCache.Erase(self.stageId)
                    self.stageId = None
            
            except RuntimeError as err:
                print(err)            
            
            return True
    
    
    def loadSettings():
        '''
        Load the exporting plugin settings from a Maya option var, if it exists.
        '''
        if cmds.optionVar(exists=_arnoldExportOptionVar):
             global _arnoldExportSettings
             _arnoldExportSettings.update(json.loads(cmds.optionVar(query=_arnoldExportOptionVar)))


    def saveSettings():
        '''
        Save the exporting plugin settings in a Maya option var.
        '''
        global _arnoldExportSettings
        cmds.optionVar(stringValue=(_arnoldExportOptionVar, json.dumps(_arnoldExportSettings)))


    def fillUI(jobContext, settings, container, rowLayout):
        '''
        Exporter plugin UI creation and filling function, receving a Qt container to fill.
        '''

        try:
            exportRenderSettings = settings[_exportRenderSettingToken]
            exportRenderSettingsSelection = settings[_exportRenderSettingSelectionToken]
        except:
            exportRenderSettings = True
            exportRenderSettingsSelection = False

        renderSettingsCheckbox = QtW.QCheckBox()
        renderSettingsCheckbox.setChecked(bool(exportRenderSettings))
        renderSettingsCheckbox.setObjectName(_exportRenderSettingToken)
        renderSettingsCheckbox.setText('Render Settings (Export All)')
        rowLayout.addWidget(renderSettingsCheckbox)
        renderSettingsSelectionCheckbox = QtW.QCheckBox()
        renderSettingsSelectionCheckbox.setChecked(bool(exportRenderSettingsSelection))
        renderSettingsSelectionCheckbox.setObjectName(_exportRenderSettingSelectionToken)
        renderSettingsSelectionCheckbox.setText('Render Settings (Export Selection)')
        rowLayout.addWidget(renderSettingsSelectionCheckbox)

    def queryUI(jobContext, settings, container):
        '''
        Exporter plugin UI query to retrieve the data when the UI is confirmed by the user.
        '''
        global _arnoldExportSettings

        renderSettingsCheckbox = container.findChild(QtW.QCheckBox, _exportRenderSettingToken)
        if renderSettingsCheckbox:
            exportRenderSettings = bool(renderSettingsCheckbox.isChecked())
            _arnoldExportSettings[_exportRenderSettingToken] = exportRenderSettings
            settings[_exportRenderSettingToken] = exportRenderSettings

        renderSettingsSelectionCheckbox = container.findChild(QtW.QCheckBox, _exportRenderSettingSelectionToken)
        if renderSettingsSelectionCheckbox:
            exportRenderSettings = bool(renderSettingsSelectionCheckbox.isChecked())
            _arnoldExportSettings[_exportRenderSettingSelectionToken] = exportRenderSettings
            settings[_exportRenderSettingSelectionToken] = exportRenderSettings


    def showUi(jobContext, parentUIName, settings):
        '''
        Generic function to show a dialog with OK/cancel buttons.
        '''
        try:
            parent = mui.MQtUtil.findControl(parentUIName)
            parentWidget = wrapInstance(int(parent), QtW.QWidget)
            while not parentWidget.isWindow():
                parentWidget = parentWidget.parent()

            window = QtW.QDialog(parentWidget)
            window.setModal(True)
            window.setWindowTitle("Options for %s" % jobContext)
            
            rowLayout = QtW.QVBoxLayout()
            window.setLayout(rowLayout)

            container = QtW.QWidget()
            rowLayout.addWidget(container)

            buttonBox = QtW.QDialogButtonBox(QtW.QDialogButtonBox.Ok | QtW.QDialogButtonBox.Cancel)
            rowLayout.addWidget(buttonBox)

            def accept():
                queryUI(jobContext, settings, container)
                saveSettings()
                window.accept()
            
            buttonBox.accepted.connect(accept)
            buttonBox.rejected.connect(window.reject)
            
            rowLayout = QtW.QVBoxLayout()
            container.setLayout(rowLayout)
            fillUI(jobContext, settings, container, rowLayout)

            window.exec()
        except Exception as ex:
            print("Error: " + str(ex))
        except:
            print("Error")
        

    def exportUiFn(jobContext, parentUIName, settings):
        '''
        The exporter plugin UI callback, shows a UI to edit the settings it want forced.
        '''
        global _arnoldExportSettings
        settings.update(_arnoldExportSettings)
        showUi(jobContext, parentUIName, settings)
        return _arnoldExportSettings


    def exportEnablerFn():
        '''
        The exporter plugin settings callback, returns the settings it want forced with the forced value.
        '''
        global _arnoldExportSettings
        return _arnoldExportSettings


    # Job Contexts allow to customize several settings during a mayaUsd export
    # This will add an "Arnold" option in the "PlugIn configuration" drop down in mayaUsd exports
    def ArnoldExportJobContext():
        
        extraArgs = {}
        # Store the list of API schemas that need to be enabled during export.
        # We want meshes, curves, cameras, and lights
        extraArgs['apiSchema'] = ['ArnoldPolymeshAPI', 
                      'ArnoldCurvesAPI', 
                      'ArnoldPerspCameraAPI', 
                      'ArnoldLightAPI', 
                      'ArnoldAreaLightAPI']
        
        # The Arnold chaser needs to be enabled in this job context, as it will 
        # centralize the export of Arnold data
        extraArgs['chaser']  = ['ArnoldUsdChaser']
        return extraArgs

    

    
    # The ArnoldShaderReader will be invoked when an Arnold shader is imported in Maya.
    # In that case, we want to create the maya version of each of these arnold shaders
    class ArnoldShaderReader(mayaUsdLib.ShaderReader):

        def Read(self, context):
            global _usdToMayaNodes
            global _usdToMayaAttrs
            try:
                # Get the input USD primitive and UsdShade schema
                prim = self._GetArgs().GetUsdPrim()
                shaderSchema = UsdShade.Shader(prim)
                if (not shaderSchema):
                    return None

                # shaderId will return the shader type (from the attribute info:id)
                shaderId = shaderSchema.GetShaderId() or ''
                if len(shaderId) == 0:
                    return None

                # Now let's lookup our map and see if there's a maya shader
                # corresponding to this arnold shader type
                mayaShader = _usdToMayaNodes[shaderId] or ''
                if len(mayaShader) == 0:
                    return None

                # Compute a maya shader name, by extracting the first '/'
                # and replace the following ones by underscores
                nodeName = prim.GetPath().pathString
                if nodeName[0] == '/':
                    nodeName = nodeName[1:]

                nodeName = nodeName.replace('/', '_')
                # Get the classification for this shader, and call the command shadingNode that will create
                # the shader in Maya
                shaderTags = GetShaderClassification(mayaShader)
                shaderName = cmds.shadingNode(mayaShader, asShader=shaderTags[0], asTexture=shaderTags[1], asUtility=shaderTags[2], name=nodeName)
                selectionList = OpenMaya.MSelectionList()
                selectionList.add(shaderName)
                if selectionList.length() == 0:
                    return None

                shaderObj = selectionList.getDependNode(0)
                shaderFn = OpenMaya.MFnDependencyNode(shaderObj)
                context.RegisterNewMayaNode(prim.GetPath().pathString, shaderObj)            

                # Now lookup the attributes defined in this shader, and set them 
                # in the Maya shader
                paramMap = _usdToMayaAttrs[shaderId]
                for input in shaderSchema.GetInputs():
                    usdAttr = input.GetAttr()
                    usdAttrName = usdAttr.GetBaseName()
                    if usdAttrName in paramMap:
                        mayaUsdLib.ReadUtil.SetMayaAttr('{}.{}'.format(shaderName, usdAttrName), usdAttr.Get(Usd.TimeCode.Default()))

            except RuntimeError as err:
                print(err)

    # Register each of the Arnold shaders, so that they can be imported to Maya
    def RegisterShaderReaders():

        global _registeredShaders
        global _usdToMayaNodes
        global _usdToMayaAttrs
        activeUniverse = ai.AiArnoldIsActive()
        if not activeUniverse:
            ai.AiBegin()

        # Now loop over all shader types known by arnold
        shadersList = []
        nodeIter = ai.AiUniverseGetNodeEntryIterator(ai.AI_NODE_SHADER)
        while not ai.AiNodeEntryIteratorFinished(nodeIter):
            nentry = ai.AiNodeEntryIteratorGetNext(nodeIter)
            entryName = ai.AiNodeEntryGetName(nentry)
            
            # The fallback for node names is to prefix the arnold node name by ai
            # and to make it camel-case
            mayaType = MakeCamelCase(entryName)
            
            # ignore this arnold shader if it has the maya.hide metadata
            hide = ai.POINTER(ai.c_bool)(ai.c_bool(False))
            if ai.AiMetaDataGetBool(nentry, None, 'maya.hide', hide) and hide.contents.value:
                continue

            if len(_registeredShaders) > 0:
                if entryName in _registeredShaders:
                    continue
                _registeredShaders += [entryName]
            else:
                shadersList += [entryName]
            
            mayaNameStr = ai.AtStringStruct()
            # check if an explicite maya node name is defined
            if ai.AiMetaDataGetStr(nentry, None, 'maya.name', ai.byref(mayaNameStr)):
                mayaType = str(mayaNameStr)

            # prefix the shader type (info:id) by arnold namespace
            entryName = 'arnold:{}'.format(entryName)
            # Store the "node types" maps from usd to maya
            _usdToMayaNodes[entryName] = mayaType
            mayaUsdLib.ShaderReader.Register(ArnoldShaderReader, entryName)

            _usdToMayaAttrs[entryName] = {}

            # Iterate over this node entry's parameters
            paramIt = ai.AiNodeEntryGetParamIterator(nentry)
            while not ai.AiParamIteratorFinished(paramIt):
                paramEntry = ai.AiParamIteratorGetNext(paramIt)
                paramName = ai.AiParamGetName(paramEntry)
                if paramName == 'name':
                    continue
                # as a fallback attribute name, make it camel-case. We don't prefix
                # with "ai" as these are arnold nodes that don't have this prefix in maya
                paramNameStr = MakeCamelCase(paramName, False)
                mayaAttrNameStr = ai.AtStringStruct()
                # check if an explicit maya name is set for this attribute
                if ai.AiMetaDataGetStr(nentry, paramName, 'maya.name', ai.byref(mayaNameStr)):
                    paramNameStr = str(mayaAttrNameStr)

                _usdToMayaAttrs[entryName][paramName] = paramNameStr
        
            ai.AiParamIteratorDestroy(paramIt)
        ai.AiNodeEntryIteratorDestroy(nodeIter)

        if len(_registeredShaders) == 0:
            _registeredShaders = shadersList

        # If the arnold universe was created above, it's time to delete it
        if not activeUniverse:
            ai.AiEnd()

    def RegisterExtension(extension, dagNodes=None):
        global _registeredNodes
        global _initContext

        # if the Arnold context wasn't initialized yet, it's likely 
        # that mayaUSD isn't loaded and so we shouldn't register anything yet
        if not _initContext:
            return

        if not dagNodes:
            dagNodes = cmds.nodeType('dagNode', derived=True, isTypeName=True)

        # get the list of maya nodes that are translated by this extension
        extNodes = cmds.arnoldPlugins(listExtensionNodeTypes=extension)
        for e in extNodes:
            if e in dagNodes and not e in _ignoredDagNodes and not e in _registeredNodes:
                mayaUsdLib.PrimWriter.Register(ArnoldDagWriter, e)
                _registeredNodes += [e]

    def RegisterArnoldContext():
        # This code should only be called once when the mayaUsd plugin is loaded.
        # We register all the custom translators, the chaser, and the job context
        global _registeredNodes
        global _initContext
        maya_version = mtoaUtils.getMayaVersion()

        if not _initContext:
            _initContext = True
            # Register the API adaptors for maya builtin nodes that require additional arnold attributes
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "mesh", "ArnoldPolymeshAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "curves", "ArnoldCurvesAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "camera", "ArnoldPerspCameraAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "directionalLight", "ArnoldLightAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "pointLight", "ArnoldLightAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "areaLight", "ArnoldLightAPI")
            mayaUsdLib.SchemaApiAdaptor.Register(ArnoldSchemaAdaptor, "spotLight", "ArnoldLightAPI")
            
            # Register the Chaser, it will be invoked for each frame after all the translators were processed
            mayaUsdLib.ExportChaser.Register(ArnoldUsdChaser, "ArnoldUsdChaser")
            # Register the Job context, it will add an option "Arnold" to the "Plugin Configuration" 
            # drop down, in the MayaUsd export UI
            mayaUsdLib.JobContextRegistry.RegisterExportJobContext("Arnold", "Arnold", "Arnold", ArnoldExportJobContext)

            # MayaUSD versions prior to 0.28 didn't expose this function
            if hasattr(mayaUsdLib.JobContextRegistry, 'SetExportOptionsUI'):
                loadSettings()
                mayaUsdLib.JobContextRegistry.SetExportOptionsUI("Arnold", exportUiFn)

            # Register all the Arnold shaders for USD import
            RegisterShaderReaders()

        # Now check amongst all MtoA extensions, if some of them are supposed to translate
        # Maya dag nodes to Arnold
        extList = cmds.arnoldPlugins(listLoadedExtensions=True)
        # get all the dag nodes know by maya, so that we can check which nodes are DAGs
        # We're calling this beforehand so that it doesn't need to get called for each
        # extension in RegisterExtension
        dagNodes = cmds.nodeType('dagNode', derived=True, isTypeName=True)

        for ext in extList:
            RegisterExtension(ext, dagNodes)

else:
    # older versions of USD, where the Arnold Context was not supported
    def RegisterArnoldContext():
        return
    def RegisterExtension(extension, dagNodes=None):
        return
    
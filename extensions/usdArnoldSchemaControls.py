import ufe
import arnold as ai
import maya.cmds as cmds
import mayaUsd.lib as mayaUsdLib
import mayaUsd.ufe as mayaUsdUfe
from maya.common.ui import LayoutManager, ParentManager
from maya.internal.ufeSupport import attributes
from maya.internal.ufeSupport import ufeCmdWrapper as ufeCmd
from ufe_ae.usd.nodes.usdschemabase.attributeCustomControl import AttributeCustomControl

from usdArnoldSchemaCommon import getUsdPrimFromSceneItem, getArnoldParameterInfo, getArnoldNodeDefName

# MTOA-2193 : add Undoable command for setting/undoing and redoing UsdAttribute and updating the UI
class UsdSetValueCommand(ufe.UndoableCommand):
    def __init__(self, ufeAttr, value, control):
        super(UsdSetValueCommand, self).__init__()
        self.attr = ufeAttr
        self.value = value
        self.control = control
        self.oldValue = self.attr.Get()

    def execute(self):
        self.attr.Set(self.value)
    
    def undo(self):
        self.attr.Set(self.oldValue)
        # update the UI
        self.control.onReplace()
        
    def redo(self):
        self.attr.Set(self.value)
        # update the UI
        self.control.onReplace()

class ArnoldCustomVisibilityControl(AttributeCustomControl):

    visibilityFrame = "UIArnoldVisibilityFrame"

    @staticmethod
    def isVisibilityAttribute(aeTemplate, attrName):
        '''
        Verify if the given attribute name is an array attribute for the prim
        currently being shown in the given AE template.
        '''
        if aeTemplate.attrS.attributeType(attrName) == ufe.Attribute.kGeneric:
            usdPrim = getUsdPrimFromSceneItem(aeTemplate.item)
            arnoldParamInfo = getArnoldParameterInfo(usdPrim, attrName)
            return arnoldParamInfo['ray_vis_type']
        return False
    
    @staticmethod
    def creator(aeTemplate, attrName):
        usdPrim = getUsdPrimFromSceneItem(aeTemplate.item)
        _schemaName, attrScope = getArnoldNodeDefName(usdPrim.GetTypeName())
        if not attrName.startswith(attrScope):
            return None
        
        # is this attribute a Visibility attr?
        if ArnoldCustomVisibilityControl.isVisibilityAttribute(aeTemplate, attrName):
            ufeAttr = aeTemplate.attrS.attribute(attrName)
            return ArnoldCustomVisibilityControl(aeTemplate, aeTemplate.item, ufeAttr, aeTemplate.prim, attrName, aeTemplate.useNiceName)
        else:
            return None
    
    def __init__(self,aeTemplate, ufeItem, ufeAttr, prim, attrName, useNiceName):
        super(ArnoldCustomVisibilityControl, self).__init__(ufeAttr, attrName, useNiceName)
        self.aeTemplate = aeTemplate
        self.path = ufeItem.path()
        self.prim = prim
        self.usdPrim = mayaUsdUfe.getPrimFromRawItem(ufeItem.getRawAddress())

    def onCreate(self, *args):
        cmds.setUITemplate("attributeEditorTemplate", pst=True)
        # Create the control.
        attrLabel = self.getUILabel()
        frameLayout = cmds.frameLayout(ArnoldCustomVisibilityControl.visibilityFrame, label=attrLabel, collapse=True)
        with LayoutManager(frameLayout):
            createdControl = cmds.rowColumnLayout( numberOfColumns=2, 
                                                   columnAlign=[(1, 'left'),(2, 'left')],
                                                   columnAttach=[(1, 'left', 0), (2, 'left', 0)],
                                                   columnWidth=[(1,200),(2,200)] )
            self.controlName = createdControl
            with LayoutManager(createdControl):
                self.aiVisibilityCamCtrl = cmds.checkBox('aiVisibilityCamera', label="Camera (primary)")
                self.aiVisibilityShadowCtrl = cmds.checkBox('aiVisibilityShadow', label="Shadows")
                self.aiVisibilityDiffReflCtrl = cmds.checkBox('aiVisibilityDiffuseReflection', label="Diffuse Reflection")
                self.aiVisibilityDiffTransCtrl = cmds.checkBox('aiVisibilityDiffuseTransmission', label="Diffuse Transmission")
                self.aiVisibilitySpecReflCtrl = cmds.checkBox('aiVisibilitySpecularReflection', label="Specular Reflection")
                self.aiVisibilitySpecTransCtrl = cmds.checkBox('aiVisibilitySpecularTransmission', label="Specular Transmission")
                self.aiVisibilityVolCtrl = cmds.checkBox('aiVisibilityVolumeScattering', label="Volume Scattering")
                self.aiVisibilitySssCtrl = cmds.checkBox('aiVisibilitySubsurfaceScattering', label="Subsurface Scattering")
            
        self.onReplace()
        return createdControl
    
    def getUFEFullPath(self, ufeAttr):
        return '%s.%s' % (ufe.PathString.string(ufeAttr.sceneItem().path()), ufeAttr.name)
    
    def onReplace(self, *args):
        ufeAttr = self.ufeAttr
        controlName = self.controlName
        self.updateUi(ufeAttr, controlName)
        command = lambda value : self.setValue(ufeAttr, value)
        cmds.checkBox(self.aiVisibilityCamCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilityShadowCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilityDiffReflCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilityDiffTransCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilitySpecReflCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilitySpecTransCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilityVolCtrl, edit=True, changeCommand=command)
        cmds.checkBox(self.aiVisibilitySssCtrl, edit=True, changeCommand=command)
           
    def updateUi(self, attr, uiControlName):
        '''Callback function to update the UI when the data model changes.'''
        value = self.getValue(attr)
        # We might get called from the text field instead of the row layout:
        fieldPos = uiControlName.find(ArnoldCustomByteControl.intField)
        if fieldPos > 0:
            uiControlName = uiControlName[:fieldPos - 1]

        cmds.checkBox(self.aiVisibilityCamCtrl, edit=True, value = (value & ai.AI_RAY_CAMERA) != 0)
        cmds.checkBox(self.aiVisibilityShadowCtrl, edit=True, value = (value & ai.AI_RAY_SHADOW) != 0)
        cmds.checkBox(self.aiVisibilityDiffReflCtrl, edit=True, value = (value & ai.AI_RAY_DIFFUSE_REFLECT) != 0)
        cmds.checkBox(self.aiVisibilityDiffTransCtrl, edit=True, value = (value & ai.AI_RAY_DIFFUSE_TRANSMIT) != 0)
        cmds.checkBox(self.aiVisibilitySpecReflCtrl, edit=True, value = (value & ai.AI_RAY_SPECULAR_REFLECT) != 0)
        cmds.checkBox(self.aiVisibilitySpecTransCtrl, edit=True, value = (value & ai.AI_RAY_SPECULAR_TRANSMIT) != 0)
        cmds.checkBox(self.aiVisibilityVolCtrl, edit=True, value = (value & ai.AI_RAY_VOLUME) != 0)
        cmds.checkBox(self.aiVisibilitySssCtrl, edit=True, value = (value & ai.AI_RAY_SUBSURFACE) != 0)
                        
    def setValue(self, ufeAttr, value):
        usdAttribute = self.usdPrim.GetAttribute(ufeAttr.name)

        vis = 0
        if cmds.checkBox(self.aiVisibilityCamCtrl, q=True, v=True):
            vis += ai.AI_RAY_CAMERA
        if cmds.checkBox(self.aiVisibilityShadowCtrl, q=True, v=True):
            vis += ai.AI_RAY_SHADOW
        if cmds.checkBox(self.aiVisibilityDiffReflCtrl, q=True, v=True):
            vis += ai.AI_RAY_DIFFUSE_REFLECT
        if cmds.checkBox(self.aiVisibilityDiffTransCtrl, q=True, v=True):
            vis += ai.AI_RAY_DIFFUSE_TRANSMIT
        if cmds.checkBox(self.aiVisibilitySpecReflCtrl, q=True, v=True):
            vis += ai.AI_RAY_SPECULAR_REFLECT
        if cmds.checkBox(self.aiVisibilitySpecTransCtrl, q=True, v=True):
            vis += ai.AI_RAY_SPECULAR_TRANSMIT
        if cmds.checkBox(self.aiVisibilityVolCtrl, q=True, v=True):
            vis += ai.AI_RAY_VOLUME
        if cmds.checkBox(self.aiVisibilitySssCtrl, q=True, v=True):
            vis += ai.AI_RAY_SUBSURFACE
        
        if mayaUsdUfe.isAttributeEditAllowed(usdAttribute):
            cmd = UsdSetValueCommand(usdAttribute, vis, self)
            ufeCmd.execute(cmd)
            self.updateUi(ufeAttr, self.controlName)
            return True
        else:
            cmds.error("Edits not allowed, attribute is set in a stronger layer")
        return False
    
    def getValue(self, ufeAttr):
        usdAttribute = self.usdPrim.GetAttribute(ufeAttr.name)
        return usdAttribute.Get()


class ArnoldCustomByteControl(AttributeCustomControl):

    intField = "UIArnoldByteField"
    intFieldLabel = "UIArnoldByteFieldLabel"


    @staticmethod
    def isByteAttribute(aeTemplate, attrName):
        '''
        Verify if the given attribute name is an array attribute for the prim
        currently being shown in the given AE template.
        '''
        if aeTemplate.attrS.attributeType(attrName) == ufe.Attribute.kGeneric:
            usdPrim = getUsdPrimFromSceneItem(aeTemplate.item)
            arnoldParamInfo = getArnoldParameterInfo(usdPrim, attrName)
            return arnoldParamInfo['param_type'] == ai.AI_TYPE_BYTE
        return False    

    @staticmethod
    def creator(aeTemplate, attrName):
        usdPrim = getUsdPrimFromSceneItem(aeTemplate.item)
        _schemaName, attrScope = getArnoldNodeDefName(usdPrim.GetTypeName())
        if not attrName.startswith(attrScope):
            return None
        
        # is this attribute a BYTE attr?
        if ArnoldCustomByteControl.isByteAttribute(aeTemplate, attrName):
            ufeAttr = aeTemplate.attrS.attribute(attrName)
            return ArnoldCustomByteControl(aeTemplate.item, ufeAttr, aeTemplate.prim, attrName, aeTemplate.useNiceName)
        else:
            return None
    

    def __init__(self, ufeItem, ufeAttr, prim, attrName, useNiceName):
        super(ArnoldCustomByteControl, self).__init__(ufeAttr, attrName, useNiceName)
        self.path = ufeItem.path()
        self.prim = prim
        self.usdPrim = mayaUsdUfe.getPrimFromRawItem(ufeItem.getRawAddress())

    def onCreate(self, *args):
        cmds.setUITemplate("attributeEditorTemplate", pst=True)
        # Create the control.
        attrLabel = self.getUILabel()
        # for now just a simple 
        createdControl = cmds.rowLayout(nc=5, adj=3)
        self.controlName = createdControl
        with LayoutManager(createdControl):
            cmds.text(ArnoldCustomByteControl.intFieldLabel, al='right', label=attrLabel)
            self.uiControl = cmds.intField(ArnoldCustomByteControl.intField)
        
        self.onReplace()
        return createdControl
    
    def getUFEFullPath(self, ufeAttr):
        return '%s.%s' % (ufe.PathString.string(ufeAttr.sceneItem().path()), ufeAttr.name)
    
    def onReplace(self, *args):
        ufeAttr = self.ufeAttr
        controlName = self.controlName
        with ParentManager(controlName):
            self.updateUi(ufeAttr, controlName)
            command = lambda value : self.setValue(ufeAttr, value)
            cmds.intField(self.uiControl, cc=command, e=True)

    def updateUi(self, attr, uiControlName):
        '''Callback function to update the UI when the data model changes.'''
        isLocked = attributes.isAttributeLocked(attr)
        bgClr = attributes.getAttributeColorRGB(attr)
        value = self.getValue(attr)
        # We might get called from the text field instead of the row layout:
        fieldPos = uiControlName.find(ArnoldCustomByteControl.intField)
        if fieldPos > 0:
            uiControlName = uiControlName[:fieldPos - 1]
        with ParentManager(uiControlName):
            cmds.intField(self.uiControl, e=True, minValue=0, maxValue=255, value=value, enable=not isLocked)
            if bgClr:
                cmds.intField(self.uiControl, e=True, backgroundColor=bgClr)
            
    def setValue(self, ufeAttr, value):
        usdAttribute = self.usdPrim.GetAttribute(ufeAttr.name)
        if mayaUsdUfe.isAttributeEditAllowed(usdAttribute):
            cmd = UsdSetValueCommand(usdAttribute, value, self)
            ufeCmd.execute(cmd)
            self.updateUi(ufeAttr, self.controlName)
            return True 
        else:
            cmds.error("Edits not allowed, attribute is set in a stronger layer")
        return False
    
    def getValue(self, ufeAttr):
        usdAttribute = self.usdPrim.GetAttribute(ufeAttr.name)
        return usdAttribute.Get()


class ArnoldSchemaButtonControl(object):

    def __init__(self, item, prim):
        super(ArnoldSchemaButtonControl, self).__init__()
        self.item = item
        self.prim = prim
        self.typeName = prim.GetTypeName()
    
    def onCreate(self, *args):
        cmds.setUITemplate('attributeEditorTemplate', pst=True)
        rl = cmds.rowLayout(nc=1)
        with LayoutManager(rl):
            cmds.button(label='Apply Arnold Schema', command=self.applyArnoldSchema)
        
        cmds.setUITemplate(ppt=True)

    def onReplace(self, *args):
        pass

    def applyArnoldSchema(self, *args):
        # arnoldNodeName = USD_ARNOLD_TYPES_DICT[self.typeName]
        # arnoldSchemaName = "Arnold{}API".format(makeCamelCase(arnoldNodeName))
        arnoldSchemaName, _attrScope = getArnoldNodeDefName(self.typeName)
        self.prim.AddAppliedSchema(arnoldSchemaName)


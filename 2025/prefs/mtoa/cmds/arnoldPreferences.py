
import os
import maya.cmds as cmds
import maya.mel as mel

import mtoa.utils as utils


ArnoldPrefLayoutName = "arnoldPrefsLayout"

ARNOLD_DEFAULT_DENOISER_ENV = "ARNOLD_DEFAULT_DENOISER"
ARNOLD_SNAPSHOTS_FOLDER_ENV = "ARNOLD_SNAPSHOTS_FOLDER"

(DENOISER, SNAPSHOTS_ENABLED, SNAPSHOTS_PATH) = range(3)

DEFAULT_SNAPSHOTS_FOLDER = os.path.join(os.path.expanduser("~"), "maya", "snapshots")

OPTIONS_MAP = {
    DENOISER:           "arnoldCreateDenoiser",
    SNAPSHOTS_ENABLED:  "arnoldUserSnapshotsEnabled",
    SNAPSHOTS_PATH:     "arnoldUserSnapshotsPath"
}

OPTIONS_DEFAULTS = {
    DENOISER:           1,
    SNAPSHOTS_ENABLED:  0,
    SNAPSHOTS_PATH:     DEFAULT_SNAPSHOTS_FOLDER
}

SNAPSHOT_PATH_TOKENS =[
    "<Scene>",
    "<Project>"
]

def setOptionVar(argv):
    cmds.optionVar(category="Arnold", **argv)

def getDefaultEnv(option):
    
    if option == DENOISER:
        default_denoiser_env = os.environ.get(ARNOLD_DEFAULT_DENOISER_ENV, False)
        if default_denoiser_env:
            return 0 if default_denoiser_env.lower() in ['false', 'off', '0'] else 1

    elif option == SNAPSHOTS_ENABLED:        
        default_snapshots_env = os.environ.get(ARNOLD_SNAPSHOTS_FOLDER_ENV, False)
        if default_snapshots_env:
            return 1 if default_snapshots_env != "" else 0
            
    elif option == SNAPSHOTS_PATH:        
        default_snapshots_env = os.environ.get(ARNOLD_SNAPSHOTS_FOLDER_ENV, False)
        if default_snapshots_env:
            return default_snapshots_env

    return None


def getDefaultValue(option):
    """
    Get the default setting for the requested option.
    
    Returns:
        int: 0 if disabled 1 if enabled
    """
    default_value = 1
    if option == DENOISER:
        default_value = 1
        default_denoiser_env = getDefaultEnv(DENOISER)
        if default_denoiser_env != None:
            return default_denoiser_env
    elif option == SNAPSHOTS_ENABLED:
        default_value = False
        default_snapshots_env = getDefaultEnv(SNAPSHOTS_ENABLED)
        return default_snapshots_env != None
    elif option == SNAPSHOTS_PATH:
        default_value = DEFAULT_SNAPSHOTS_FOLDER
        default_snapshots_env = getDefaultEnv(SNAPSHOTS_PATH)
        if default_snapshots_env != None:
            return default_snapshots_env
    
    return default_value


def createDenoiserChanged(*args):
    """
    Set the user preference for creating a default denioser on creating the default Arnold options node
    """

    mel.eval("global string $gPreferenceWindow;")
    if (mel.eval("window -exists $gPreferenceWindow")):
        cmds.setParent(ArnoldPrefLayoutName)
        if (cmds.checkBoxGrp("arnoldCreateDenoiserCB", exists=True)):
            cmds.optionVar(iv=["arnoldCreateDenoiser",cmds.checkBoxGrp("arnoldCreateDenoiserCB", q=True, value1=True)], category="Arnold")


def snapshotsFolderChanged(*args):
    """
    Set the snapshots folder and set if using user snapshots folder
    """
    mel.eval("global string $gPreferenceWindow;")
    if (mel.eval("window -exists $gPreferenceWindow")):
        cmds.setParent(ArnoldPrefLayoutName)
        if (cmds.checkBoxGrp("arnoldUserSnapshotsCB", exists=True)):
            enableUserSnapshots = cmds.checkBoxGrp("arnoldUserSnapshotsCB", q=True, value1=True)
            snapshots_env_override = getDefaultEnv(SNAPSHOTS_ENABLED) != None
            snapshotsFieldsEnabled = enableUserSnapshots and not snapshots_env_override
            cmds.optionVar(iv=["arnoldUserSnapshotsEnabled",snapshotsFieldsEnabled], category="Arnold")
            enableSnapshotsPathControls(snapshotsFieldsEnabled)
            if enableUserSnapshots:
                cmds.optionVar(sv=["arnoldUserSnapshotsPath",cmds.textField("arnoldSnapshotsPathTextField", q=True, text=True)], category="Arnold")


def enableSnapshotsPathControls(enable):
    cmds.rowLayout("arnoldSnaphotsPathMenus", e=True, enable=enable)
    cmds.textField("arnoldSnapshotsPathTextField", e=True,  enable=enable)
    cmds.symbolButton("arnoldSnapshotsPathOptions", e=True,  enable=enable)



def snapshotsPathDialog(pathLocation):
    ret = cmds.fileDialog2(cap='Set Snapshots Directory',okc='Set Directory',fm=3, startingDirectory=pathLocation) or []
    if len(ret):
        return ret[0]
    return None


def setSnapshotsUserPath(path):
    cmds.textField("arnoldSnapshotsPathTextField", e=True, text=path)
    snapshotsFolderChanged()


def onSnapshotsPathBrowse(*args):
    configPath = cmds.optionVar(q="arnoldUserSnapshotsPath", category="Arnold")
    path = snapshotsPathDialog(configPath)
    setSnapshotsUserPath(path)


def onSnapshotsPathSetDefault(*args):
    setSnapshotsUserPath(getDefaultValue(SNAPSHOTS_PATH))


def addTokenToSnapshotsPath(token):
    snapshotsPath = cmds.optionVar(q=OPTIONS_MAP[SNAPSHOTS_PATH])
    newPath =  os.path.join(snapshotsPath, token)
    args = {'sv':[OPTIONS_MAP[SNAPSHOTS_PATH],newPath]}
    setOptionVar(args)

    cmds.textField("arnoldSnapshotsPathTextField", edit=True, text=newPath)


def buildSnapshotsPathPopup(enabled, parent):
    menuButton = cmds.symbolButton(
        "arnoldSnapshotsPathOptions",
        enable=enabled,
        image="popupMenuIcon.png"
    )

    cmds.popupMenu( 
        "arnoldSnapshotsPathOptionsPopup",
        button=1,
        parent=menuButton
    )

    cmds.menuItem(
        label="Browse ...",
        command=onSnapshotsPathBrowse
    )

    cmds.menuItem(
        label="Reset to Default",
        command=onSnapshotsPathSetDefault
    )

    ## Tokens

    for token in SNAPSHOT_PATH_TOKENS:
        cmds.menuItem(
            label=f"Append {token}",
            command=lambda args=None, x=token: addTokenToSnapshotsPath(x)
        )

    
def prefsCreateArnold():
    """
    Create the UI for the Arnold user preferences
    """
    
    mel.eval("global string $gPreferenceWindow;")
    mel.eval("setParent $gPreferenceWindow;")
    
    # check if preferance layout has already been made
    if cmds.columnLayout(ArnoldPrefLayoutName, q=True, numberOfChildren=True) > 0:
        return
    
    cmds.setParent(ArnoldPrefLayoutName)
    cmds.setUITemplate("prefsTemplate", pushTemplate=True)
    
    cmds.separator(style="none", h=1)

    # if ARNOLD_DEFAULT_DENOISER environment is set this overrides the user preference
    denoiser_env_override = ARNOLD_DEFAULT_DENOISER_ENV in os.environ
    createDenoiser = getDefaultValue(DENOISER)
    if cmds.optionVar(exists="arnoldCreateDenoiser") and not denoiser_env_override:
        createDenoiser = cmds.optionVar(q="arnoldCreateDenoiser", category="Arnold")

    cmds.frameLayout(label="Default new scene settings")
    cmds.columnLayout(adj=True)

    cmds.checkBoxGrp("arnoldCreateDenoiserCB",
                     ncb=1,
                     label="",
                     label1="Create Denoiser",
                     ann="Create the default denoiser node in new scenes",
                     value1=createDenoiser,
                     changeCommand=createDenoiserChanged)
    
    # if the ARNOLD_DEFAULT_DENOISER environment is set, disable the checkbox and set the annotation 
    if denoiser_env_override:
        cmds.checkBoxGrp("arnoldCreateDenoiserCB", edit=True, enable=False, ann="Parameter is being overriden by environment variable {}".format(ARNOLD_DEFAULT_DENOISER_ENV))
    
    cmds.setParent("..") # columnLayout
    cmds.setParent("..") # frameLayout

    snapshots_env_override = getDefaultEnv(SNAPSHOTS_ENABLED) != None
    overrideSnapshots = getDefaultValue(SNAPSHOTS_ENABLED)
    if cmds.optionVar(exists="arnoldUserSnapshotsEnabled") and not snapshots_env_override:
        overrideSnapshots = cmds.optionVar(q="arnoldUserSnapshotsEnabled", category="Arnold")
    
    snapshotsFieldsEnabled = overrideSnapshots and not snapshots_env_override
    
    snapshotsPath = getDefaultValue(SNAPSHOTS_PATH)
    if cmds.optionVar(exists="arnoldUserSnapshotsPath") and not snapshots_env_override:
        snapshotsPath = cmds.optionVar(q="arnoldUserSnapshotsPath", category="Arnold")


    cmds.frameLayout(label="Render View Settings")
    cmds.columnLayout(adj=True)

    cmds.checkBoxGrp("arnoldUserSnapshotsCB",
                     ncb=1,
                     label="",
                     label1="Enable Global Snapshots Folder",
                     ann="Check to enable a global location for snapshots to be saved",
                     value1=overrideSnapshots,
                     changeCommand=snapshotsFolderChanged)

    # Snapshots folder path
    cmds.rowLayout("arnoldSnaphotsPathMenus",
            enable=overrideSnapshots,
            numberOfColumns=5,
            columnWidth=[(1,35),(3,300)],
            adjustableColumn= 3,
            columnAlign5=("left", "left", "left", "left", "left"),
            columnAttach5=("both", "both", "both", "both", "both")
            )

    cmds.text(label="")

    cmds.text(label="Snaphots Path")
    
    cmds.textField(
                "arnoldSnapshotsPathTextField",
                enable=snapshotsFieldsEnabled,
                text=snapshotsPath,
                changeCommand=snapshotsFolderChanged
                )
    
    # if the ARNOLD_SNAPSHOTS_FOLDER environment is set, disable the checkbox, textField and set the annotation 
    if snapshots_env_override:
        cmds.checkBoxGrp("arnoldUserSnapshotsCB", edit=True, enable=False, ann="Parameter is being overriden by environment variable {}".format(ARNOLD_SNAPSHOTS_FOLDER_ENV))
        cmds.rowLayout("arnoldSnaphotsPathMenus", edit=True, enable=overrideSnapshots)
    else:
        buildSnapshotsPathPopup(snapshotsFieldsEnabled, cmds.setParent(query=True))
            
    cmds.setParent("..") # rowLayout

    cmds.setParent("..") # columnLayout
    cmds.setParent("..") # frameLayout

    cmds.setUITemplate(popTemplate=True)

    createDenoiserChanged()
    prefsUpdateArnold()


def prefsUpdateArnold():
    """
    Update the Arnold user preferences UI from users saved preferences
    """
    
    mel.eval("global string $gPreferenceWindow;")
    mel.eval("setParent $gPreferenceWindow;")
    
    if cmds.columnLayout(ArnoldPrefLayoutName, q=True, numberOfChildren=True) == 0:
        return

    cmds.setParent(ArnoldPrefLayoutName)
    cmds.checkBoxGrp("arnoldCreateDenoiserCB",
                     edit=True,
                     value1=cmds.optionVar(q=OPTIONS_MAP[DENOISER], category="Arnold"))
    cmds.checkBoxGrp("arnoldUserSnapshotsCB",
                     edit=True,
                     value1=cmds.optionVar(q=OPTIONS_MAP[SNAPSHOTS_ENABLED], category="Arnold"))
    cmds.textField("arnoldSnapshotsPathTextField",
                     edit=True,
                     text=cmds.optionVar(q=OPTIONS_MAP[SNAPSHOTS_PATH], category="Arnold"))
    
    
def prefsFrameLayoutCreateArnold():
    """
    Create the frame layout that holds the Arnold user preferences
    """
    
    cmds.frameLayout(labelVisible=False, borderVisible=False, marginWidth=10, marginHeight=10)
    cmds.columnLayout(ArnoldPrefLayoutName, adj=True)


def prefsHoldCurrentStateArnold(mode):
    """
    Save and restore the optionVar state of the Arnold preferences

    Args:
        mode (str): the mode given by actions on preferecnes window
    """
    createDenoiserChanged()
    
    prefOptionVars = ["arnoldCreateDenoiser"]

    mel.eval('string $prefOptionVars[] = {}'.format(utils.pyListToMelArray(prefOptionVars)))
    mel.eval('prefsHoldOptionVars($prefOptionVars,"{}")'.format(mode))

    mel.eval("global string $gPreferenceWindow;")
    if (mel.eval("window -exists $gPreferenceWindow")):
        cmds.setParent(ArnoldPrefLayoutName)
        if (cmds.checkBoxGrp("arnoldCreateDenoiserCB", exists=True)):
            cmds.checkBoxGrp("arnoldCreateDenoiserCB",
                            edit=True,
                            value1=cmds.optionVar(q=OPTIONS_MAP[DENOISER], category="Arnold"))
        if (cmds.checkBoxGrp("arnoldUserSnapshotsCB", exists=True)):
            cmds.checkBoxGrp("arnoldUserSnapshotsCB",
                            edit=True,
                            value1=cmds.optionVar(q=OPTIONS_MAP[SNAPSHOTS_ENABLED], category="Arnold"))
        if (cmds.textField("arnoldSnapshotsPathTextField", exists=True)):
            cmds.textField("arnoldSnapshotsPathTextField",
                            edit=True,
                            text=cmds.optionVar(q=OPTIONS_MAP[SNAPSHOTS_PATH], category="Arnold"))


def prefsSetOptionVarsToDefaultArnold():
    """
    Set the default values for the Arnold option vars.

    this is called when the UI is created and when the user chooses to 
    restore preferances to their defaults
    """
    
    for option,value in OPTIONS_DEFAULTS.items():
        optionVar = OPTIONS_MAP[option]
        if isinstance(value, int):
            argv={"default":True,"iv":[optionVar, value]}
        elif isinstance(value, str):
            argv={"default":True,"sv":[optionVar, value]}

        setOptionVar(argv)

        # check if there is an environmet override
        envValue = getDefaultEnv(option)
        if envValue != None:
            if isinstance(value, int):
                argv={"iv":[optionVar, value]}
            if isinstance(value, str):
                argv={"sv":[optionVar, value]}
            
            setOptionVar(argv)


def setStartUpDefaultsArnold():
    """
    Functions used when MtoA is registered to set the default value
    and restore any value already set by the users preferances or environment variables
    """

    def _checkValue(option, optionVar):   
        currentValue = None
        if cmds.optionVar(exists=optionVar, category="Arnold"):
            currentValue = cmds.optionVar(q=optionVar, category="Arnold")
        # check if there is an environmet override
        envValue = getDefaultEnv(option)
        if envValue != None:
            currentValue = envValue

        return currentValue

    # get the current values if they have been set at all
    option_set_values = {}
    for option, optionvar in OPTIONS_MAP.items():
        # check if there is an environmet override
        currentValue = _checkValue(option, optionvar)
        if currentValue != None:
            option_set_values[optionvar] = currentValue
    
    # setup the default value for the option vars as by default they are not set until the UI is created
    prefsSetOptionVarsToDefaultArnold()

    # restore the values set in the user preferances or by the overrides
    for opt, value in option_set_values.items():
        if isinstance(value, int):
            cmds.optionVar(category="Arnold",
                        iv=[opt, value])
        if isinstance(value, str):
            cmds.optionVar(category="Arnold",
                        sv=[opt, value])

def registerPreferences():
    """
    Register the user preferences and create th UI in the Maya Prefereences dialog
    """
    
    prefs_cmd = 'addCustomPrefsTab('
    prefs_cmd += '"{}",'.format(utils.pyToMelProc(prefsCreateArnold, useName=True))
    prefs_cmd += '"{}",'.format(utils.pyToMelProc(prefsFrameLayoutCreateArnold, useName=True))
    prefs_cmd += '"{}",'.format(utils.pyToMelProc(prefsUpdateArnold, useName=True))
    prefs_cmd += '"{}",'.format(utils.pyToMelProc(prefsHoldCurrentStateArnold,[('string', 'mode')], useName=True))
    prefs_cmd += '"{}",'.format(utils.pyToMelProc(prefsSetOptionVarsToDefaultArnold, useName=True))
    prefs_cmd += '"Arnold Configuration",'
    prefs_cmd += '"    Arnold")'

    mel.eval(prefs_cmd)
    # set the start up values when we register arnold, otherwise they are only set when the setting dialog is launched
    setStartUpDefaultsArnold()


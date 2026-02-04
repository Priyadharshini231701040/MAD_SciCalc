import os
import io
import sys
import socket
import errno
import subprocess
import signal
import threading
import datetime as dt
import maya.cmds as cmds
import maya.mel as mel
import maya.OpenMaya as om

import mtoa.utils as mu
import mtoa.cmds.arnoldRender as arnoldRender

_renderThread = None
_renderProcess = None

def _isRunning():
    global _renderThread
    if _renderThread:
        return _renderThread.is_alive()
    return False

def _isMono(camera):
    # Ensure we don't import the stereo cams module if it's not loaded MTOA-1154
    if cmds.pluginInfo("stereoCamera", query=True, loaded=True):
        from maya.app.stereo import stereoCameraRig
        return not stereoCameraRig.rigRoot(camera)
    return True

def getCameras():
    '''
    Return a tuple of (ortho, mono, stereo) camera lists, converting camera
    shapes to transforms
    '''
    ortho = cmds.listCameras(orthographic=True) or []
    mono = []
    stereo = []
    # List all mono perspective cameras first
    for camera in cmds.listCameras(perspective=True, ufe=True) or []:
        if _isMono(camera):
            # Ensure to use its shape node
            mono.append(camera)
        else:
            stereo.append(camera)
    return ortho, mono, stereo


def runWithCallback(callback, popen_args, **popen_xargs):
    """
    Runs the given args in a subprocess.Popen, and then calls the function
    on_exit when the subprocess completes.
    on_exit is a callable object, and popen_args is a list/tuple of args that 
    would give to subprocess.Popen.
    """
    def run_in_thread(callback, args, **kwargs):
        global _renderProcess
        _renderProcess = subprocess.Popen(args, **kwargs)
        _renderProcess.wait()
        callback()
        # close the fileout
        fileout = kwargs.get('stdout', None)
        if fileout and isinstance(fileout, io.TextIOBase) and not fileout.closed:
            kwargs['stdout'].close()
        return
    thread = threading.Thread(target=run_in_thread, args=(callback, popen_args), kwargs=popen_xargs)
    thread.start()
    # returns immediately after the thread starts
    return thread

def getLogFileName():
    
    logFileName = ''
    
    if sys.platform == 'darwin':
        home = os.environ['HOME']
        if home:
            logDir = os.path.join(home, 'Library', 'Logs', 'Maya')
            os.makedirs(logDir, exist_ok=True)
            logFileName = os.path.join(logDir, "mayaRender.log")
    else:
        appDir = os.environ['MAYA_APP_DIR']
        logFileName = os.path.join(appDir, "mayaRenderLog.txt")
    
    return logFileName
            

def findAvaialblePort():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    portID=-1
    hostname = 'localhost'
    for port in range(7835, 7845):
        result = sock.connect_ex((hostname,port))
        if result == 0:
            try:
                hostPort = "{}:{}".format(hostname,port)
                cmds.commandPort(n=hostPort, cl=True)
            except RuntimeError as err:
                continue
        if result != errno.EADDRINUSE: # if port is not in use
            portID=port
            break
        
    sock.close()
    
    return portID


def batchRenderFinished(temp_file, portId):
    global _renderThread
    global _renderProcess
    if os.path.exists(temp_file):
        os.unlink(temp_file)
    
    message = "Rendering Completed. See mayaRenderLog.txt for information."
        
    if sys.platform == 'darwin':
        message = "Rendering Completed. See Console for more information."
    
    om.MGlobal.displayInfo(message)
    # clear the command port
    try:
        cmds.commandPort(cl=True, n=portId)
    except RuntimeError as err:
        pass

    _renderThread = None
    _renderProcess = None

def cancelBatchRender(verbose):
    """
    Cancel the current render if there is a thread active

    :verbose bool set to true to print out if there's no render to cancel
    """
    if _isRunning():
        cancelJob_res = cmds.confirmDialog( title='Cancel Batch Render',
                                            message='Do You want to cancel the current render job?',
                                            button=['Yes','No'], 
                                            defaultButton='No', 
                                            cancelButton='No', 
                                            dismissString='No', 
                                            icon='question')
        if cancelJob_res.lower() == 'yes':
            if _renderProcess:
                # using killpg to kill the process group. As on linux the Render application is a wrapper script for a child render.bin process
                if sys.platform == "linux":
                    os.killpg(_renderProcess.pid, signal.SIGTERM)
                else:
                    _renderProcess.kill()
                om.MGlobal.displayInfo(" Render Cancelled. ")
                return True
        else:
            return False
    
    if verbose:
        print("There is no render to cancel")

    return True

def batchRender():
    global _renderThread
    # early out if current renderer is not Arnold
    if mu.currentRenderer() != "arnold":
        return
    
    # check if a render is currently running and cancel if it is
    if not cancelBatchRender(False):
        return
    
    # early out if there are no renderable cameras in the scene
    hasRenderableCameras = False
    for camera in cmds.listCameras(ufe=True) or []:
        isUSD = mu.nodeIsUSD(camera)
        if (isUSD and mu.isUSDNodeRenderable(camera)) or (not isUSD and cmds.getAttr('{}.renderable'.format(camera))):
            hasRenderableCameras = True
    
    if not hasRenderableCameras:
        cmds.error("This scene does not have any renderable cameras. The renderable status can be set in the camera attribute editor.")
        return    
       
    # export the current scene to a tempory location
    currentSceneNameExt = cmds.file(q=True,sn=True, shn=True)
    currentSceneName, ext = os.path.splitext(currentSceneNameExt)
    if not currentSceneName:
        currentSceneName = 'untitled'
    
    # open a command port to send status messages back to Maya
    portId = findAvaialblePort()
    if portId == -1:
        cmds.error("Cannot find an avaialble port for batch rendering")
        return
    
    hostPortId = ""
    # loop through the possible command ports and create a new one for this render
    for port in range(portId, 7845):
        try:
            hostPortId = "localhost:{}".format( port)
            cmds.commandPort(rnc=True, n=hostPortId, prefix="batchRender -status")
        except RuntimeError as err:
            hostPortId=""
            continue
        else:
            break
    
    if not hostPortId:
        cmds.error("Failed to create a communication port for batch rendering")
        return

    tempFileExt = 'mb'
    fileType = "mayaBinary"
    # if there are any unknown  nodes in the scene we need to save as maya Ascii
    if (ext == 'ma' and len(cmds.ls(type="unknown"))):
        tempFileExt = 'ma'
        fileType = "mayaAscii"        
    
    proj_filedir = os.path.join(cmds.workspace(q=True,rd=True),cmds.workspace(fre=fileType))
    
    pid = mel.eval("getpid")
    temp_scene_fileName = "{}__{}.{}".format(currentSceneName, pid, tempFileExt)
    temp_file_path = os.path.join(proj_filedir, temp_scene_fileName)
    
    om.MGlobal.displayInfo(" Saving temporary file: {}".format(temp_file_path))    
    
    renderAll = cmds.getAttr("defaultRenderGlobals.renderAll")
    
	# we need to tell flag that export is being done for batch rendering purposes 
    os.environ["MAYA_BATCH_RENDER_EXPORT"] = "1"    
    
    if renderAll:
        cmds.file(temp_file_path, f=True, exportAll=True, type=fileType)
    else:
        savedSel = cmds.ls(sl=True)
        cmds.select(cmds.ls(type="camera"), add=True)
        cmds.file(temp_file_path, f=True, exportSelection=True, type=fileType)
        cmds.select(savedSel)
    
    os.environ.pop("MAYA_BATCH_RENDER_EXPORT", None)
    
    # construct the Render command line
    maya_path = os.path.join(os.environ['MAYA_LOCATION'], 'bin')
    renderCommand = os.path.join(maya_path,"Render")
    
    # get the render options for Arnold batch rendering
    renderOptions = ["-r", "arnold", "-ai:ofn", currentSceneName]
    
    renderCmd = [renderCommand]
    renderCmd += renderOptions
    renderCmd += ["-proj", cmds.workspace(q=True,rd=True), "-A", hostPortId, temp_file_path]
    
    om.MGlobal.displayInfo(" Rendering with Arnold...")
    
    logFile = getLogFileName()
    
    log_file_obj = open(logFile, 'a')
    log_file_obj.write('\n\n\n{}'.format(dt.datetime.now().strftime('%a %d %b %I:%M%p %Z %Y')))
    log_file_obj.close()

    log_file_obj = open(logFile, 'a')

    argv = {
        'stdout':log_file_obj, 
        'stderr':subprocess.STDOUT
    }
    if sys.platform == 'linux':
        argv['start_new_session'] = True
    if sys.platform == 'win32':
        # MTOA-1903 hide the cmd window
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE        
        argv['startupinfo'] = startupinfo

    _renderThread = runWithCallback(lambda : batchRenderFinished(temp_file_path, hostPortId), renderCmd, **argv)
    

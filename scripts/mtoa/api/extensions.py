from __future__ import print_function
import os.path
import sys
import traceback
if sys.version_info[0] < 3:
    import imp
else:
    from importlib.machinery import SourceFileLoader


def loadExtensionUI(sharedLibraryPath):
    '''
    given the path to a c++ shared library, attempt to load a python module
    living in the same directory with the same name

    it is the responsibility of this module to call
    `mtoa.ui.ae.registerCustomAttrTemplate()` for each maya node translated by the
    extension.
    '''
    
    path, name = os.path.split(sharedLibraryPath)
    name = os.path.splitext(name)[0]
    pathname = os.path.join(path, name + '.py')
    # Fast path: see if the module has already been imported.
    try:
        return sys.modules[name]
    except KeyError:
        pass
    
    if not os.path.exists(pathname):
        return None

    if sys.version_info[0] < 3:
        description = ('.py', 'U', 1)
        fp = open(pathname)
        try:
            return imp.load_module(name, fp, pathname, description)
        except RuntimeError as err:
            print("Error loading Extension UI %s" % pathname)
            traceback.print_exc()
        finally:
            # Since we may exit via an exception, close fp explicitly.
            if fp:
                fp.close()
    else:
        return SourceFileLoader(name, pathname).load_module()
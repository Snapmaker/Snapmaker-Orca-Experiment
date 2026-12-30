if(NOT DEFINED PYTHON_SOURCE_DIR OR PYTHON_SOURCE_DIR STREQUAL "")
    message(FATAL_ERROR "PYTHON_SOURCE_DIR must be set")
endif()

set(_configure_path "${PYTHON_SOURCE_DIR}/configure")
if(NOT EXISTS "${_configure_path}")
    message(FATAL_ERROR "Missing CPython configure script: ${_configure_path}")
endif()

file(READ "${_configure_path}" _content)

# Patch 1: allow *-*-darwin* in MACHDEP cross-compile check and keep ac_sys_release via uname -r
# so downstream Darwin/[12][0-9].* XOPEN_SOURCE rules behave identically to native macOS builds.
set(_orig_block1 "\t*)\n\t\t# for now, limit cross builds to known configurations\n\t\tMACHDEP=\"unknown\"\n\t\tas_fn_error $? \"cross build not supported for $host\" \"$LINENO\" 5\n\tesac\n\tac_sys_release=")
set(_new_block1 "\t*-*-darwin*)\n\t    ac_sys_system=Darwin\n\t    ;;\n\t*)\n\t\t# for now, limit cross builds to known configurations\n\t\tMACHDEP=\"unknown\"\n\t\tas_fn_error $? \"cross build not supported for $host\" \"$LINENO\" 5\n\tesac\n\tif test \"$ac_sys_system\" = \"Darwin\"; then\n\t\tac_sys_release=`uname -r`\n\telse\n\t\tac_sys_release=\n\tfi")

# Patch 2: allow *-*-darwin* in _PYTHON_HOST_PLATFORM cross-compile check (aarch64 -> arm64).
set(_orig_block2 "\t*)\n\t\t# for now, limit cross builds to known configurations\n\t\tMACHDEP=\"unknown\"\n\t\tas_fn_error $? \"cross build not supported for $host\" \"$LINENO\" 5\n\tesac\n\t_PYTHON_HOST_PLATFORM=\"$MACHDEP\${_host_cpu:+-$_host_cpu}\"")
set(_new_block2 "\t*-*-darwin*)\n\t\tcase \"$host_cpu\" in\n\t\taarch64)\n\t\t\t_host_cpu=arm64\n\t\t\t;;\n\t\t*)\n\t\t\t_host_cpu=$host_cpu\n\t\t\t;;\n\t\tesac\n\t\t;;\n\t*)\n\t\t# for now, limit cross builds to known configurations\n\t\tMACHDEP=\"unknown\"\n\t\tas_fn_error $? \"cross build not supported for $host\" \"$LINENO\" 5\n\tesac\n\t_PYTHON_HOST_PLATFORM=\"$MACHDEP\${_host_cpu:+-$_host_cpu}\"")

# Patch 3: backport CPython gh-115382 / gh-125751 so PYTHON_FOR_BUILD does not put
# pybuilddir (which contains target arm64 .so files sharing .cpython-312-darwin.so EXT_SUFFIX)
# on PYTHONPATH when cross-compiling. Pass target sysconfigdata via _PYTHON_SYSCONFIGDATA_PATH.
set(_orig_block3 [=[    PYTHON_FOR_BUILD='_PYTHON_PROJECT_BASE=$(abs_builddir) _PYTHON_HOST_PLATFORM=$(_PYTHON_HOST_PLATFORM) PYTHONPATH=$(shell test -f pybuilddir.txt && echo $(abs_builddir)/`cat pybuilddir.txt`:)$(srcdir)/Lib _PYTHON_SYSCONFIGDATA_NAME=_sysconfigdata_$(ABIFLAGS)_$(MACHDEP)_$(MULTIARCH) '$with_build_python]=])
set(_new_block3 [=[    PYTHON_FOR_BUILD='_PYTHON_PROJECT_BASE=$(abs_builddir) _PYTHON_HOST_PLATFORM=$(_PYTHON_HOST_PLATFORM) PYTHONPATH=$(srcdir)/Lib _PYTHON_SYSCONFIGDATA_NAME=_sysconfigdata_$(ABIFLAGS)_$(MACHDEP)_$(MULTIARCH) _PYTHON_SYSCONFIGDATA_PATH=$(shell test -f pybuilddir.txt && echo $(abs_builddir)/`cat pybuilddir.txt`) '$with_build_python]=])

set(_changed FALSE)

string(FIND "${_content}" "${_new_block1}" _idx1_new)
if(_idx1_new EQUAL -1)
    string(FIND "${_content}" "${_orig_block1}" _idx1_orig)
    if(_idx1_orig EQUAL -1)
        message(FATAL_ERROR "Failed to locate CPython cross-compile MACHDEP block in ${_configure_path}")
    endif()
    string(REPLACE "${_orig_block1}" "${_new_block1}" _content "${_content}")
    set(_changed TRUE)
endif()

string(FIND "${_content}" "${_new_block2}" _idx2_new)
if(_idx2_new EQUAL -1)
    string(FIND "${_content}" "${_orig_block2}" _idx2_orig)
    if(_idx2_orig EQUAL -1)
        message(FATAL_ERROR "Failed to locate CPython cross-compile _PYTHON_HOST_PLATFORM block in ${_configure_path}")
    endif()
    string(REPLACE "${_orig_block2}" "${_new_block2}" _content "${_content}")
    set(_changed TRUE)
endif()

string(FIND "${_content}" "${_new_block3}" _idx3_new)
if(_idx3_new EQUAL -1)
    string(FIND "${_content}" "${_orig_block3}" _idx3_orig)
    if(_idx3_orig EQUAL -1)
        message(FATAL_ERROR "Failed to locate CPython cross-compile PYTHON_FOR_BUILD block in ${_configure_path}")
    endif()
    string(REPLACE "${_orig_block3}" "${_new_block3}" _content "${_content}")
    set(_changed TRUE)
endif()

if(_changed)
    configure_file("${_configure_path}" "${_configure_path}.bak" COPYONLY)
    # Use binary write via string without CRLF conversion.
    file(WRITE "${_configure_path}" "${_content}")
    file(CHMOD "${_configure_path}"
        PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE
                    GROUP_READ GROUP_EXECUTE
                    WORLD_READ WORLD_EXECUTE)
    file(REMOVE "${_configure_path}.bak")
    message(STATUS "Patched CPython configure for macOS cross-compilation: ${_configure_path}")
else()
    message(STATUS "CPython configure already patched for macOS cross-compilation: ${_configure_path}")
endif()

# Patch 4: backport CPython gh-115382 / gh-125751 to Lib/sysconfig.py with Darwin
# _generate_posix_vars() (name in sys.modules) and spec is not None guards.
set(_sysconfig_path "${PYTHON_SOURCE_DIR}/Lib/sysconfig.py")
if(NOT EXISTS "${_sysconfig_path}")
    message(FATAL_ERROR "Missing CPython sysconfig module: ${_sysconfig_path}")
endif()

file(READ "${_sysconfig_path}" _sc_content)

set(_orig_sysconfig "def _init_posix(vars):\n    \"\"\"Initialize the module as appropriate for POSIX systems.\"\"\"\n    # _sysconfigdata is generated at build time, see _generate_posix_vars()\n    name = _get_sysconfigdata_name()\n    _temp = __import__(name, globals(), locals(), ['build_time_vars'], 0)\n    build_time_vars = _temp.build_time_vars\n    vars.update(build_time_vars)")
set(_new_sysconfig "def _init_posix(vars):\n    \"\"\"Initialize the module as appropriate for POSIX systems.\"\"\"\n    # _sysconfigdata is generated at build time, see _generate_posix_vars()\n    name = _get_sysconfigdata_name()\n    # Backport CPython gh-115382: load target sysconfigdata via _PYTHON_SYSCONFIGDATA_PATH\n    # instead of putting pybuilddir on PYTHONPATH (where target arm64 .so files collide with\n    # host x86_64 extensions that share the same .cpython-312-darwin.so EXT_SUFFIX).\n    if name not in sys.modules and (path := os.environ.get('_PYTHON_SYSCONFIGDATA_PATH')):\n        from importlib.machinery import FileFinder, SourceFileLoader, SOURCE_SUFFIXES\n        from importlib.util import module_from_spec\n        spec = FileFinder(path, (SourceFileLoader, SOURCE_SUFFIXES)).find_spec(name)\n        if spec is not None:\n            _temp = module_from_spec(spec)\n            spec.loader.exec_module(_temp)\n        else:\n            _temp = __import__(name, globals(), locals(), ['build_time_vars'], 0)\n    else:\n        _temp = __import__(name, globals(), locals(), ['build_time_vars'], 0)\n    build_time_vars = _temp.build_time_vars\n    vars.update(build_time_vars)")

string(FIND "${_sc_content}" "${_new_sysconfig}" _idx_sc_new)
if(_idx_sc_new EQUAL -1)
    string(FIND "${_sc_content}" "${_orig_sysconfig}" _idx_sc_orig)
    if(_idx_sc_orig EQUAL -1)
        message(FATAL_ERROR "Failed to locate CPython _init_posix block in ${_sysconfig_path}")
    endif()
    string(REPLACE "${_orig_sysconfig}" "${_new_sysconfig}" _sc_content "${_sc_content}")
    file(WRITE "${_sysconfig_path}" "${_sc_content}")
    message(STATUS "Patched CPython Lib/sysconfig.py for macOS cross-compilation: ${_sysconfig_path}")
else()
    message(STATUS "CPython Lib/sysconfig.py already patched for macOS cross-compilation: ${_sysconfig_path}")
endif()

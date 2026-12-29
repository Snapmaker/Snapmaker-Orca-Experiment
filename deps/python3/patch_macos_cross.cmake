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

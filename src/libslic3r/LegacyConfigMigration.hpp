#ifndef slic3r_LegacyConfigMigration_hpp_
#define slic3r_LegacyConfigMigration_hpp_

#include <boost/filesystem/path.hpp>
#include <cstddef>
#include <string>
#include <vector>

namespace Slic3r {

enum class LegacyMigrationStatus {
    SkippedSameKey,
    SkippedRedefinedOrPortable,
    SkippedAlreadyInitialized,
    SkippedNoLegacyDir,
    Migrated,
    Partial,
};

struct LegacyMigrationResult {
    LegacyMigrationStatus    status        = LegacyMigrationStatus::SkippedSameKey;
    std::size_t              copied_user_files = 0;
    bool                     migrated_conf = false;
    std::vector<std::string> warnings;
};

// One-time, read-only unidirectional migration from an official Snapmaker_Orca
// data directory into an isolated variant data directory.
// Copies `user/` (skipping existing files) and a sanitized `<legacy_key>.conf`
// (falling back to `.conf.bak` on parse failure, stripping Windows MD5 trailer,
// and removing `app.slicer_uuid` and `app.last_backup_path`).
// Never modifies `legacy_data_dir` and never copies `system/`, `ota/`, `log/`,
// `hms/`, `web/`, `python/`, `snapmaker_control/`, `mcp/`, or `orca_plugins/`.
LegacyMigrationResult migrate_legacy_config_if_needed(
    const boost::filesystem::path& target_data_dir,
    const std::string&             target_app_key,
    const boost::filesystem::path& legacy_data_dir,
    const std::string&             legacy_app_key);

// Convenience entry point used by GUI_App::init_app_config().
// Derives legacy_data_dir as parent_path(data_dir) / SLIC3R_LEGACY_APP_KEY and
// skips migration when using --datadir or portable data_dir/ mode.
LegacyMigrationResult maybe_migrate_legacy_config(
    const std::string& data_dir,
    bool               datadir_redefined,
    bool               is_portable_datadir);

} // namespace Slic3r

#endif // slic3r_LegacyConfigMigration_hpp_

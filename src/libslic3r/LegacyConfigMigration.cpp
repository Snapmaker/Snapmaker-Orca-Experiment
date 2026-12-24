#include "LegacyConfigMigration.hpp"

#include "common_func/common_func.hpp"

#include <boost/filesystem/operations.hpp>
#include <boost/log/trivial.hpp>
#include <boost/nowide/fstream.hpp>
#include <boost/system/error_code.hpp>
#include <nlohmann/json.hpp>

#include <sstream>

namespace fs = boost::filesystem;

namespace Slic3r {

namespace {

constexpr const char* kMigrationSentinelFile = ".migrated_from_snapmaker_orca";

std::string read_file_bytes(const fs::path& path, std::string& err)
{
    boost::nowide::ifstream ifs(path, std::ios::binary);
    if (!ifs.is_open()) {
        err = "cannot open file";
        return {};
    }
    std::ostringstream oss;
    oss << ifs.rdbuf();
    if (ifs.bad()) {
        err = "read error";
        return {};
    }
    return oss.str();
}

bool parse_and_sanitize_conf(const fs::path& src_path, nlohmann::json& out_json, std::string& err)
{
    const std::string raw = read_file_bytes(src_path, err);
    if (!err.empty())
        return false;

    const std::size_t last_brace = raw.find_last_of('}');
    if (last_brace == std::string::npos) {
        err = "missing closing JSON brace";
        return false;
    }

    // Strip trailing "# MD5 checksum ..." footer written by Windows AppConfig::save().
    const std::string json_slice = raw.substr(0, last_brace + 1);
    nlohmann::json    parsed     = nlohmann::json::parse(json_slice, nullptr, false);
    if (parsed.is_discarded() || !parsed.is_object()) {
        err = "invalid JSON object";
        return false;
    }

    if (parsed.contains("app") && parsed["app"].is_object()) {
        // Avoid sharing client UUID (media stream cli_id / X-BBL-Device-ID),
        // crash recovery backup prompts, Windows file associations, MCP port
        // conflicts, or Linux desktop integration paths owned by the official app.
        for (const char* key : {
                 "slicer_uuid",
                 "last_backup_path",
                 "associate_3mf",
                 "associate_stl",
                 "associate_step",
                 "associate_gcode",
                 "mcp_port",
                 "desktop_integration_app_path",
                 "desktop_integration_icon_slicer_path",
                 "desktop_integration_app_viewer_path",
                 "desktop_integration_icon_viewer_path",
                 "desktop_integration_URL_path",
             }) {
            parsed["app"].erase(key);
        }
    }

    out_json = std::move(parsed);
    err.clear();
    return true;
}

bool write_json_atomic(const fs::path& target_path, const nlohmann::json& j, std::string& err)
{
    const fs::path tmp_path = target_path.string() + ".tmp";
    {
        boost::nowide::ofstream ofs(tmp_path, std::ios::binary | std::ios::trunc);
        if (!ofs.is_open()) {
            err = "cannot open temporary file for writing: " + tmp_path.string();
            return false;
        }
        const std::string serialized = j.dump(4) + "\n";
        ofs.write(serialized.data(), static_cast<std::streamsize>(serialized.size()));
        ofs.flush();
        if (!ofs.good()) {
            err = "failed writing temporary file: " + tmp_path.string();
            return false;
        }
    }

    boost::system::error_code ec;
    fs::rename(tmp_path, target_path, ec);
    if (ec) {
        // On Windows rename may fail if target exists; remove temp file and report.
        boost::system::error_code rm_ec;
        fs::remove(tmp_path, rm_ec);
        err = "failed renaming temp file to " + target_path.string() + ": " + ec.message();
        return false;
    }
    return true;
}

void write_sentinel(const fs::path& sentinel_path, const fs::path& legacy_dir, const LegacyMigrationResult& res)
{
    boost::nowide::ofstream ofs(sentinel_path, std::ios::binary | std::ios::trunc);
    if (!ofs.is_open())
        return;
    ofs << "source=" << legacy_dir.string() << "\n"
        << "copied_user_files=" << res.copied_user_files << "\n"
        << "migrated_conf=" << (res.migrated_conf ? "true" : "false") << "\n"
        << "warnings=" << res.warnings.size() << "\n";
}

void copy_user_tree(const fs::path& src_user_dir, const fs::path& dst_user_dir, LegacyMigrationResult& result)
{
    boost::system::error_code ec;
    if (!fs::exists(src_user_dir, ec) || !fs::is_directory(src_user_dir, ec))
        return;

    fs::create_directories(dst_user_dir, ec);
    if (ec) {
        result.warnings.push_back("Failed to create target user dir " + dst_user_dir.string() + ": " + ec.message());
        return;
    }

    const fs::path canonical_src = fs::canonical(src_user_dir, ec);
    if (ec) {
        result.warnings.push_back("Failed to canonicalize legacy user dir " + src_user_dir.string() + ": " + ec.message());
        return;
    }

    fs::recursive_directory_iterator it(
        src_user_dir,
        fs::directory_options::skip_permission_denied,
        ec);
    const fs::recursive_directory_iterator end;
    for (; !ec && it != end; it.increment(ec)) {
        const fs::path entry_path = it->path();
        boost::system::error_code rel_ec;
        const fs::path rel = fs::relative(entry_path, src_user_dir, rel_ec);
        if (rel_ec || rel.empty()) {
            result.warnings.push_back("Skipped entry with unresolved relative path: " + entry_path.string());
            continue;
        }

        const fs::path dst_path = dst_user_dir / rel;
        boost::system::error_code st_ec;
        const fs::file_status st = fs::symlink_status(entry_path, st_ec);
        if (st_ec) {
            result.warnings.push_back("Failed to stat " + entry_path.string() + ": " + st_ec.message());
            continue;
        }

        if (fs::is_symlink(st)) {
            // Skip symlinks to avoid copying files outside legacy user/ tree.
            continue;
        }

        if (fs::is_directory(st)) {
            boost::system::error_code mk_ec;
            fs::create_directories(dst_path, mk_ec);
            if (mk_ec)
                result.warnings.push_back("Failed to create dir " + dst_path.string() + ": " + mk_ec.message());
            continue;
        }

        if (!fs::is_regular_file(st))
            continue;

        boost::system::error_code exists_ec;
        if (fs::exists(dst_path, exists_ec))
            continue;

        boost::system::error_code parent_ec;
        fs::create_directories(dst_path.parent_path(), parent_ec);
        if (parent_ec) {
            result.warnings.push_back("Failed to create parent dir for " + dst_path.string() + ": " + parent_ec.message());
            continue;
        }

        boost::system::error_code cp_ec;
        fs::copy_file(entry_path, dst_path, fs::copy_options::skip_existing, cp_ec);
        if (cp_ec) {
            result.warnings.push_back("Failed to copy " + entry_path.string() + " -> " + dst_path.string() + ": " + cp_ec.message());
            continue;
        }
        ++result.copied_user_files;
    }

    if (ec)
        result.warnings.push_back("Error iterating legacy user dir " + src_user_dir.string() + ": " + ec.message());
    (void)canonical_src;
}

} // namespace

LegacyMigrationResult migrate_legacy_config_if_needed(
    const fs::path&    target_data_dir,
    const std::string& target_app_key,
    const fs::path&    legacy_data_dir,
    const std::string& legacy_app_key)
{
    LegacyMigrationResult result;

    if (target_app_key.empty() || legacy_app_key.empty() || target_app_key == legacy_app_key) {
        result.status = LegacyMigrationStatus::SkippedSameKey;
        return result;
    }

    const fs::path sentinel_path = target_data_dir / kMigrationSentinelFile;
    const fs::path target_conf   = target_data_dir / (target_app_key + ".conf");

    boost::system::error_code ec;
    if (fs::exists(sentinel_path, ec) || fs::exists(target_conf, ec)) {
        result.status = LegacyMigrationStatus::SkippedAlreadyInitialized;
        return result;
    }

    fs::create_directories(target_data_dir, ec);
    if (ec) {
        result.status = LegacyMigrationStatus::Partial;
        result.warnings.push_back("Failed to create target data dir " + target_data_dir.string() + ": " + ec.message());
        return result;
    }

    if (!fs::exists(legacy_data_dir, ec) || !fs::is_directory(legacy_data_dir, ec)) {
        result.status = LegacyMigrationStatus::SkippedNoLegacyDir;
        write_sentinel(sentinel_path, legacy_data_dir, result);
        return result;
    }

    // 1. Recursively copy `user/` presets (read-only on source, skip existing on target).
    copy_user_tree(legacy_data_dir / "user", target_data_dir / "user", result);

    // 2. Migrate and sanitize `<legacy_key>.conf` (fallback to `.conf.bak`).
    const fs::path legacy_conf     = legacy_data_dir / (legacy_app_key + ".conf");
    const fs::path legacy_conf_bak = legacy_data_dir / (legacy_app_key + ".conf.bak");
    nlohmann::json migrated_json;
    std::string    parse_err;
    bool           loaded = false;

    if (fs::exists(legacy_conf, ec)) {
        loaded = parse_and_sanitize_conf(legacy_conf, migrated_json, parse_err);
        if (!loaded)
            result.warnings.push_back("Failed to parse legacy conf " + legacy_conf.string() + ": " + parse_err);
    }
    if (!loaded && fs::exists(legacy_conf_bak, ec)) {
        std::string bak_err;
        loaded = parse_and_sanitize_conf(legacy_conf_bak, migrated_json, bak_err);
        if (!loaded)
            result.warnings.push_back("Failed to parse legacy backup conf " + legacy_conf_bak.string() + ": " + bak_err);
    }

    if (loaded) {
        std::string write_err;
        if (write_json_atomic(target_conf, migrated_json, write_err)) {
            result.migrated_conf = true;
        } else {
            result.warnings.push_back(write_err);
        }
    }

    result.status = result.warnings.empty() ? LegacyMigrationStatus::Migrated : LegacyMigrationStatus::Partial;
    write_sentinel(sentinel_path, legacy_data_dir, result);
    return result;
}

LegacyMigrationResult maybe_migrate_legacy_config(
    const std::string& data_dir,
    bool               datadir_redefined,
    bool               is_portable_datadir)
{
    LegacyMigrationResult result;
    if (std::string(SLIC3R_APP_KEY) == std::string(SLIC3R_LEGACY_APP_KEY)) {
        result.status = LegacyMigrationStatus::SkippedSameKey;
        return result;
    }
    if (datadir_redefined || is_portable_datadir || data_dir.empty()) {
        result.status = LegacyMigrationStatus::SkippedRedefinedOrPortable;
        return result;
    }

    const fs::path target_dir = fs::path(data_dir);
    const fs::path legacy_dir = target_dir.parent_path() / SLIC3R_LEGACY_APP_KEY;
    result = migrate_legacy_config_if_needed(target_dir, SLIC3R_APP_KEY, legacy_dir, SLIC3R_LEGACY_APP_KEY);

    if (result.status == LegacyMigrationStatus::Migrated || result.status == LegacyMigrationStatus::Partial) {
        BOOST_LOG_TRIVIAL(info) << "Migrated legacy config from '" << legacy_dir.string()
                                << "' to '" << target_dir.string()
                                << "' (copied_user_files=" << result.copied_user_files
                                << ", migrated_conf=" << result.migrated_conf
                                << ", warnings=" << result.warnings.size() << ")";
    }
    for (const auto& w : result.warnings)
        BOOST_LOG_TRIVIAL(warning) << "Legacy config migration: " << w;
    return result;
}

} // namespace Slic3r

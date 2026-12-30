// Windows window capture for automation screenshots and recordings (see ScreenCapture.hpp).

#include "ScreenCapture.hpp"

#include <wx/gdicmn.h>
#include <wx/image.h>
#include <wx/toplevel.h>
#include <wx/window.h>

#include <boost/log/trivial.hpp>

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdio>
#include <exception>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d3d11.h>
#include <dwmapi.h>
#include <dxgi.h>
#include <eventtoken.h>
#include <inspectable.h>
#include <roapi.h>
#include <windows.foundation.h>
#include <windows.graphics.capture.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.h>
#include <windows.graphics.directx.direct3d11.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <wrl/client.h>
#include <wrl/event.h>
#include <wrl/implements.h>
#include <wrl/wrappers/corewrappers.h>

#ifndef PW_RENDERFULLCONTENT
#define PW_RENDERFULLCONTENT 0x00000002
#endif
#ifndef PW_CLIENTONLY
#define PW_CLIENTONLY 0x00000001
#endif

namespace Slic3r { namespace GUI { namespace Mcp {

namespace wgc = ABI::Windows::Graphics::Capture;
using ABI::Windows::Graphics::SizeInt32;
using Microsoft::WRL::ComPtr;

namespace {

constexpr auto kFormat = ABI::Windows::Graphics::DirectX::DirectXPixelFormat_B8G8R8A8UIntNormalized;

bool read_bitmap(HDC dc, HBITMAP bmp, int w, int h, wxImage& out)
{
    BITMAPINFO bi{};
    bi.bmiHeader.biSize        = sizeof(BITMAPINFOHEADER);
    bi.bmiHeader.biWidth       = w;
    bi.bmiHeader.biHeight      = -h; // top-down rows
    bi.bmiHeader.biPlanes      = 1;
    bi.bmiHeader.biBitCount    = 32;
    bi.bmiHeader.biCompression = BI_RGB;
    std::vector<unsigned char> bgra(size_t(w) * size_t(h) * 4);
    if (GetDIBits(dc, bmp, 0, UINT(h), bgra.data(), &bi, DIB_RGB_COLORS) != h)
        return false;
    out.Create(w, h, false);
    unsigned char* rgb = out.GetData();
    for (size_t i = 0; i < size_t(w) * size_t(h); ++i, rgb += 3) {
        rgb[0] = bgra[i * 4 + 2];
        rgb[1] = bgra[i * 4 + 1];
        rgb[2] = bgra[i * 4 + 0];
    }
    return true;
}

template<class DrawFn> bool read_drawn(const RECT& r, wxImage& out, DrawFn&& draw)
{
    const int w = r.right - r.left;
    const int h = r.bottom - r.top;
    if (w <= 0 || h <= 0)
        return false;
    HDC     screen = GetDC(nullptr);
    HDC     mem    = CreateCompatibleDC(screen);
    HBITMAP bmp    = CreateCompatibleBitmap(screen, w, h);
    HGDIOBJ old    = SelectObject(mem, bmp);
    const bool drawn = draw(mem, screen) != 0;
    SelectObject(mem, old);
    const bool read = drawn && read_bitmap(mem, bmp, w, h, out);
    DeleteObject(bmp);
    DeleteDC(mem);
    ReleaseDC(nullptr, screen);
    return read;
}

// What the screen shows in `r`, layered windows such as a fading menu or tooltip included.
bool read_screen(const RECT& r, wxImage& out)
{
    return read_drawn(r, out, [&r](HDC mem, HDC screen) {
        return BitBlt(mem, 0, 0, r.right - r.left, r.bottom - r.top, screen, r.left, r.top, SRCCOPY | CAPTUREBLT);
    });
}

// False when the app runs on a desktop of its own (CreateDesktop); a failed query counts as shown.
bool desktop_shown()
{
    BOOL input = TRUE;
    return !GetUserObjectInformationW(GetThreadDesktop(GetCurrentThreadId()), UOI_IO, &input, sizeof(input), nullptr) || input;
}

// False when a window of another process in `hwnd`, such as a web view's, hangs, which PrintWindow would wait for.
bool answers(HWND hwnd)
{
    bool       all = true;
    const auto ask = [](HWND w, LPARAM result) -> BOOL {
        if (IsWindowVisible(w) && GetWindowThreadProcessId(w, nullptr) != GetCurrentThreadId())
            *reinterpret_cast<bool*>(result) = SendMessageTimeoutW(w, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, 2000, nullptr) != 0;
        return *reinterpret_cast<bool*>(result);
    };
    if (ask(hwnd, reinterpret_cast<LPARAM>(&all)))
        EnumChildWindows(hwnd, ask, reinterpret_cast<LPARAM>(&all));
    return all;
}

// Clears WS_EX_COMPOSITED, which SetDoubleBuffered() sets, on `hwnd` and its children while it lives, because
// PrintWindow can read a composited window before it is painted.
class Uncomposited
{
public:
    explicit Uncomposited(HWND hwnd)
    {
        const auto take_off = [](HWND w, LPARAM windows) -> BOOL {
            const LONG style = GetWindowLongW(w, GWL_EXSTYLE);
            if ((style & WS_EX_COMPOSITED) != 0 && IsWindowVisible(w) && GetWindowThreadProcessId(w, nullptr) == GetCurrentThreadId()) {
                SetWindowLongW(w, GWL_EXSTYLE, style & ~WS_EX_COMPOSITED);
                reinterpret_cast<std::vector<HWND>*>(windows)->push_back(w);
            }
            return TRUE;
        };
        take_off(hwnd, reinterpret_cast<LPARAM>(&m_windows));
        EnumChildWindows(hwnd, take_off, reinterpret_cast<LPARAM>(&m_windows));
    }
    ~Uncomposited()
    {
        for (HWND w : m_windows)
            SetWindowLongW(w, GWL_EXSTYLE, GetWindowLongW(w, GWL_EXSTYLE) | WS_EX_COMPOSITED);
    }
    Uncomposited(const Uncomposited&)            = delete;
    Uncomposited& operator=(const Uncomposited&) = delete;

private:
    std::vector<HWND> m_windows;
};

bool is_cloaked(HWND hwnd)
{
    DWORD cloaked = 0;
    return SUCCEEDED(DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, &cloaked, sizeof(cloaked))) && cloaked != 0;
}

// The popup in `r`, which draws itself on a desktop the screen does not show, where reading the screen fails.
bool read_popup(HWND hwnd, const RECT& r, wxImage& out)
{
    if (desktop_shown())
        return read_screen(r, out);
    if (!answers(hwnd))
        return false;
    const Uncomposited uncomposited(hwnd);
    // Without PW_RENDERFULLCONTENT a web view's drop-down list comes out black.
    return read_drawn(r, out, [hwnd](HDC mem, HDC) { return PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT); });
}

void paste_image(wxImage& base, const wxImage& popup, int dx, int dy)
{
    if (!base.IsOk() || !popup.IsOk())
        return;
    const int bw = base.GetWidth();
    const int bh = base.GetHeight();
    const int pw = popup.GetWidth();
    const int ph = popup.GetHeight();
    const int x0 = std::max(0, dx);
    const int y0 = std::max(0, dy);
    const int x1 = std::min(bw, dx + pw);
    const int y1 = std::min(bh, dy + ph);
    if (x0 >= x1 || y0 >= y1)
        return;
    unsigned char*       dst = base.GetData();
    const unsigned char* src = popup.GetData();
    for (int y = y0; y < y1; ++y) {
        const int sy = y - dy;
        for (int x = x0; x < x1; ++x) {
            const int          sx = x - dx;
            const std::size_t  di = (std::size_t(y) * std::size_t(bw) + std::size_t(x)) * 3;
            const std::size_t  si = (std::size_t(sy) * std::size_t(pw) + std::size_t(sx)) * 3;
            dst[di]     = src[si];
            dst[di + 1] = src[si + 1];
            dst[di + 2] = src[si + 2];
        }
    }
}

void composite_visible_popups(HWND target_hwnd, HWND top_hwnd, wxImage& base)
{
    if (!base.IsOk())
        return;
    POINT target_origin{};
    if (!ClientToScreen(target_hwnd, &target_origin))
        return;
    RECT target_rc{target_origin.x, target_origin.y, target_origin.x + base.GetWidth(), target_origin.y + base.GetHeight()};

    struct EnumCtx
    {
        DWORD                                  pid = GetCurrentProcessId();
        HWND                                   target_hwnd = nullptr;
        HWND                                   top_hwnd    = nullptr;
        RECT                                   target_rc{};
        std::vector<std::pair<HWND, RECT>>     popups;
    } ctx;
    ctx.target_hwnd = target_hwnd;
    ctx.top_hwnd    = top_hwnd;
    ctx.target_rc   = target_rc;

    EnumWindows(
        [](HWND hwnd, LPARAM lp) -> BOOL {
            auto* c = reinterpret_cast<EnumCtx*>(lp);
            if (hwnd == c->target_hwnd || hwnd == c->top_hwnd || !IsWindowVisible(hwnd) || IsIconic(hwnd) || is_cloaked(hwnd))
                return TRUE;
            DWORD pid = 0;
            GetWindowThreadProcessId(hwnd, &pid);
            if (pid != c->pid)
                return TRUE;
            const LONG_PTR style = GetWindowLongPtrW(hwnd, GWL_STYLE);
            wchar_t        cls[64]{};
            GetClassNameW(hwnd, cls, 64);
            const bool is_menu  = (wcscmp(cls, L"#32768") == 0);
            const bool is_popup = (style & WS_POPUP) != 0 && (style & WS_CAPTION) == 0;
            if (!is_menu && !is_popup)
                return TRUE;
            RECT r{};
            if (!GetWindowRect(hwnd, &r) || r.right <= r.left || r.bottom <= r.top)
                return TRUE;
            RECT inter{};
            if (!IntersectRect(&inter, &r, &c->target_rc))
                return TRUE;
            c->popups.emplace_back(hwnd, r);
            return TRUE;
        },
        reinterpret_cast<LPARAM>(&ctx));

    // EnumWindows walks top-to-bottom in Z order; draw bottom-to-top.
    for (auto it = ctx.popups.rbegin(); it != ctx.popups.rend(); ++it) {
        wxImage popup_img;
        if (read_popup(it->first, it->second, popup_img))
            paste_image(base, popup_img, int(it->second.left - target_origin.x), int(it->second.top - target_origin.y));
    }
}

bool print_window_fallback(HWND hwnd, wxImage& out, std::string& err)
{
    RECT rc{};
    if (!GetClientRect(hwnd, &rc)) {
        err = "The window has no native handle";
        return false;
    }
    const int w = rc.right - rc.left;
    const int h = rc.bottom - rc.top;
    if (w <= 0 || h <= 0) {
        err = "The window has no client area";
        return false;
    }
    if (!answers(hwnd)) {
        err = "A web page in the window does not answer, so the window cannot be captured";
        return false;
    }
    const Uncomposited uncomposited(hwnd);
    HDC     screen = GetDC(hwnd);
    HDC     mem    = CreateCompatibleDC(screen);
    HBITMAP bmp    = CreateCompatibleBitmap(screen, w, h);
    HGDIOBJ old    = SelectObject(mem, bmp);
    const BOOL printed = PrintWindow(hwnd, mem, PW_CLIENTONLY | PW_RENDERFULLCONTENT);
    if (!printed) {
        if (!PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT) && desktop_shown())
            BitBlt(mem, 0, 0, w, h, screen, 0, 0, SRCCOPY | CAPTUREBLT);
    }
    SelectObject(mem, old);
    const bool read = read_bitmap(mem, bmp, w, h, out);
    DeleteObject(bmp);
    DeleteDC(mem);
    ReleaseDC(hwnd, screen);
    if (!read) {
        err = "Reading the window bitmap failed";
        return false;
    }
    return true;
}

void check(HRESULT hr, const char* what)
{
    if (FAILED(hr)) {
        char code[16];
        std::snprintf(code, sizeof(code), "0x%08lX", static_cast<unsigned long>(hr));
        throw std::runtime_error(std::string(what) + " failed (" + code + ")");
    }
}

template<class Factory> ComPtr<Factory> activation_factory(const wchar_t* runtime_class)
{
    ComPtr<Factory> factory;
    check(RoGetActivationFactory(Microsoft::WRL::Wrappers::HStringReference(runtime_class).Get(), IID_PPV_ARGS(&factory)),
          "RoGetActivationFactory");
    return factory;
}

template<class T> void close_object(ComPtr<T>& object)
{
    ComPtr<ABI::Windows::Foundation::IClosable> closable;
    if (object && SUCCEEDED(object.As(&closable)))
        closable->Close();
    object.Reset();
}

std::optional<D3D11_BOX> client_box(HWND hwnd, UINT width, UINT height)
{
    RECT  client{}, frame{};
    POINT origin{};
    if (!GetClientRect(hwnd, &client) || client.right <= 0 || client.bottom <= 0 || !ClientToScreen(hwnd, &origin) ||
        FAILED(DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &frame, sizeof(frame))))
        return std::nullopt;
    const UINT left = origin.x > frame.left ? UINT(origin.x - frame.left) : 0;
    const UINT top  = origin.y > frame.top ? UINT(origin.y - frame.top) : 0;
    if (left >= width || top >= height)
        return std::nullopt;
    return D3D11_BOX{left, top, 0, std::min(width, left + UINT(client.right)), std::min(height, top + UINT(client.bottom)), 1};
}

using FrameArrivedHandler = ABI::Windows::Foundation::ITypedEventHandler<wgc::Direct3D11CaptureFramePool*, IInspectable*>;
using ClosedHandler       = ABI::Windows::Foundation::ITypedEventHandler<wgc::GraphicsCaptureItem*, IInspectable*>;
template<class Handler>
using Agile = Microsoft::WRL::Implements<Microsoft::WRL::RuntimeClassFlags<Microsoft::WRL::ClassicCom>, Handler, Microsoft::WRL::FtmBase>;

class WgcCaptureSessions
{
public:
    WgcCaptureSessions()
    {
        const auto create = [this](D3D_DRIVER_TYPE driver) {
            return D3D11CreateDevice(nullptr, driver, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, &m_device,
                                     nullptr, &m_context);
        };
        HRESULT hr = create(D3D_DRIVER_TYPE_HARDWARE);
        if (FAILED(hr))
            hr = create(D3D_DRIVER_TYPE_WARP);
        check(hr, "D3D11CreateDevice");
        ComPtr<IDXGIDevice> dxgi;
        check(m_device.As(&dxgi), "IDXGIDevice");
        ComPtr<IInspectable> device;
        check(CreateDirect3D11DeviceFromDXGIDevice(dxgi.Get(), &device), "CreateDirect3D11DeviceFromDXGIDevice");
        check(device.As(&m_capture_device), "IDirect3DDevice");
        m_pools   = activation_factory<wgc::IDirect3D11CaptureFramePoolStatics2>(
            RuntimeClass_Windows_Graphics_Capture_Direct3D11CaptureFramePool);
        m_interop = activation_factory<IGraphicsCaptureItemInterop>(RuntimeClass_Windows_Graphics_Capture_GraphicsCaptureItem);
    }

    bool capture(HWND hwnd, wxImage& out, std::string& err)
    {
        for (auto it = m_windows.begin(); it != m_windows.end();)
            it = IsWindow(it->first) ? std::next(it) : m_windows.erase(it);
        for (auto it = m_failed.begin(); it != m_failed.end();)
            it = IsWindow(*it) ? std::next(it) : m_failed.erase(it);
        if (m_failed.count(hwnd) != 0)
            return false;
        try {
            std::unique_ptr<Session>& s = m_windows[hwnd];
            if (s && s->closed())
                s.reset();
            if (!s)
                s = open(hwnd);
            ComPtr<wgc::IDirect3D11CaptureFrame> frame = take(*s->latest, s->image.IsOk() ? std::chrono::milliseconds(0) : kFirstFrame);
            if (frame) {
                read(*s, hwnd, frame.Get());
                close_object(frame);
            }
            if (!s->image.IsOk())
                throw std::runtime_error("no frame of the window came");
            out = s->image.Copy();
            return true;
        } catch (const std::exception& e) {
            err = std::string("Windows Graphics Capture: ") + e.what();
            m_windows.erase(hwnd);
            m_failed.insert(hwnd);
            return false;
        }
    }

private:
    static constexpr std::chrono::milliseconds kFirstFrame{1000};

    struct Latest
    {
        std::mutex                           mutex;
        std::condition_variable              arrived;
        ComPtr<wgc::IDirect3D11CaptureFrame> frame;
        bool                                 closed = false;
    };

    struct Session
    {
        ComPtr<wgc::IGraphicsCaptureItem>        item;
        ComPtr<wgc::IDirect3D11CaptureFramePool> pool;
        ComPtr<wgc::IGraphicsCaptureSession>     session;
        std::shared_ptr<Latest>                  latest = std::make_shared<Latest>();
        EventRegistrationToken                   on_frame{};
        EventRegistrationToken                   on_closed{};
        SizeInt32                                size{};
        ComPtr<ID3D11Texture2D>                  staging;
        D3D11_TEXTURE2D_DESC                     staging_desc{};
        wxImage                                  image;

        bool closed() const
        {
            std::lock_guard<std::mutex> lock(latest->mutex);
            return latest->closed;
        }

        ~Session()
        {
            if (pool)
                pool->remove_FrameArrived(on_frame);
            if (item)
                item->remove_Closed(on_closed);
            close_object(session);
            close_object(pool);
            std::lock_guard<std::mutex> lock(latest->mutex);
            close_object(latest->frame);
        }
    };

    std::unique_ptr<Session> open(HWND hwnd)
    {
        auto s = std::make_unique<Session>();
        check(m_interop->CreateForWindow(hwnd, IID_PPV_ARGS(&s->item)), "CreateForWindow");
        check(s->item->get_Size(&s->size), "GraphicsCaptureItem.Size");
        check(m_pools->CreateFreeThreaded(m_capture_device.Get(), kFormat, 2, s->size, &s->pool), "CreateFreeThreaded");
        auto on_frame = Microsoft::WRL::Callback<Agile<FrameArrivedHandler>>(
            [latest = s->latest](wgc::IDirect3D11CaptureFramePool* pool, IInspectable*) -> HRESULT {
                ComPtr<wgc::IDirect3D11CaptureFrame> frame;
                if (FAILED(pool->TryGetNextFrame(&frame)) || !frame)
                    return S_OK;
                std::lock_guard<std::mutex> lock(latest->mutex);
                close_object(latest->frame);
                latest->frame = std::move(frame);
                latest->arrived.notify_all();
                return S_OK;
            });
        auto on_closed = Microsoft::WRL::Callback<Agile<ClosedHandler>>(
            [latest = s->latest](wgc::IGraphicsCaptureItem*, IInspectable*) -> HRESULT {
                std::lock_guard<std::mutex> lock(latest->mutex);
                latest->closed = true;
                latest->arrived.notify_all();
                return S_OK;
            });
        if (!on_frame || !on_closed)
            throw std::runtime_error("out of memory");
        check(s->pool->add_FrameArrived(on_frame.Get(), &s->on_frame), "FrameArrived");
        check(s->item->add_Closed(on_closed.Get(), &s->on_closed), "Closed");
        check(s->pool->CreateCaptureSession(s->item.Get(), &s->session), "CreateCaptureSession");
        ComPtr<wgc::IGraphicsCaptureSession2> cursor;
        if (SUCCEEDED(s->session.As(&cursor)))
            cursor->put_IsCursorCaptureEnabled(false);
        ComPtr<wgc::IGraphicsCaptureSession3> border;
        if (SUCCEEDED(s->session.As(&border)))
            border->put_IsBorderRequired(false);
        check(s->session->StartCapture(), "StartCapture");
        return s;
    }

    static ComPtr<wgc::IDirect3D11CaptureFrame> take(Latest& latest, std::chrono::milliseconds wait)
    {
        std::unique_lock<std::mutex> lock(latest.mutex);
        latest.arrived.wait_for(lock, wait, [&] { return latest.frame || latest.closed; });
        return std::move(latest.frame);
    }

    void read(Session& s, HWND hwnd, wgc::IDirect3D11CaptureFrame* frame)
    {
        SizeInt32 content{};
        check(frame->get_ContentSize(&content), "ContentSize");
        if (content.Width != s.size.Width || content.Height != s.size.Height) {
            s.size = content;
            check(s.pool->Recreate(m_capture_device.Get(), kFormat, 2, content), "Recreate");
        }
        ComPtr<ABI::Windows::Graphics::DirectX::Direct3D11::IDirect3DSurface> surface;
        check(frame->get_Surface(&surface), "Surface");
        ComPtr<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess> access;
        check(surface.As(&access), "IDirect3DDxgiInterfaceAccess");
        ComPtr<ID3D11Texture2D> texture;
        check(access->GetInterface(IID_PPV_ARGS(&texture)), "ID3D11Texture2D");
        D3D11_TEXTURE2D_DESC desc{};
        texture->GetDesc(&desc);
        const std::optional<D3D11_BOX> box = client_box(hwnd, std::min(desc.Width, UINT(std::max(0, content.Width))),
                                                         std::min(desc.Height, UINT(std::max(0, content.Height))));
        if (!box)
            return;
        const UINT width  = box->right - box->left;
        const UINT height = box->bottom - box->top;
        if (width == 0 || height == 0)
            return;
        if (!s.staging || s.staging_desc.Width != width || s.staging_desc.Height != height) {
            D3D11_TEXTURE2D_DESC staging{};
            staging.Width            = width;
            staging.Height           = height;
            staging.MipLevels        = 1;
            staging.ArraySize        = 1;
            staging.Format           = desc.Format;
            staging.SampleDesc.Count = 1;
            staging.Usage            = D3D11_USAGE_STAGING;
            staging.CPUAccessFlags   = D3D11_CPU_ACCESS_READ;
            s.staging.Reset();
            check(m_device->CreateTexture2D(&staging, nullptr, &s.staging), "CreateTexture2D");
            s.staging_desc = staging;
        }
        m_context->CopySubresourceRegion(s.staging.Get(), 0, 0, 0, 0, texture.Get(), 0, &*box);
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check(m_context->Map(s.staging.Get(), 0, D3D11_MAP_READ, 0, &mapped), "Map");
        wxImage        image(int(width), int(height), false);
        unsigned char* rgb = image.GetData();
        for (UINT y = 0; y < height; ++y) {
            const unsigned char* bgra = static_cast<const unsigned char*>(mapped.pData) + std::size_t(y) * mapped.RowPitch;
            for (UINT x = 0; x < width; ++x, bgra += 4, rgb += 3) {
                rgb[0] = bgra[2];
                rgb[1] = bgra[1];
                rgb[2] = bgra[0];
            }
        }
        m_context->Unmap(s.staging.Get(), 0);
        s.image = std::move(image);
    }

    ComPtr<ID3D11Device>                                                m_device;
    ComPtr<ID3D11DeviceContext>                                         m_context;
    ComPtr<ABI::Windows::Graphics::DirectX::Direct3D11::IDirect3DDevice> m_capture_device;
    ComPtr<wgc::IDirect3D11CaptureFramePoolStatics2>                    m_pools;
    ComPtr<IGraphicsCaptureItemInterop>                                 m_interop;
    std::map<HWND, std::unique_ptr<Session>>                            m_windows;
    std::set<HWND>                                                      m_failed;
};

WgcCaptureSessions* shared_wgc_sessions()
{
    static const bool supported = [] {
        try {
            const auto statics = activation_factory<wgc::IGraphicsCaptureSessionStatics>(
                RuntimeClass_Windows_Graphics_Capture_GraphicsCaptureSession);
            boolean yes = false;
            return SUCCEEDED(statics->IsSupported(&yes)) && yes;
        } catch (const std::exception&) {
            return false;
        }
    }();
    if (!supported)
        return nullptr;
    static std::unique_ptr<WgcCaptureSessions> sessions;
    static bool                                failed_init = false;
    if (!sessions && !failed_init) {
        try {
            sessions = std::make_unique<WgcCaptureSessions>();
        } catch (const std::exception& e) {
            failed_init = true;
            BOOST_LOG_TRIVIAL(warning) << "Windows Graphics Capture unavailable: " << e.what();
        }
    }
    return sessions.get();
}

} // namespace

bool capture_window_win32(wxWindow* win, wxImage& out, std::string& err)
{
    if (win == nullptr) {
        err = "Target window is null";
        return false;
    }
    HWND target_hwnd = reinterpret_cast<HWND>(win->GetHandle());
    if (target_hwnd == nullptr) {
        err = "Target window has no native handle";
        return false;
    }

    // Find top-level owning window for WGC (handles hardware OpenGL & WebView2 children cleanly).
    wxWindow* top = wxGetTopLevelParent(win);
    HWND      top_hwnd = top ? reinterpret_cast<HWND>(top->GetHandle()) : target_hwnd;
    if (top_hwnd == nullptr)
        top_hwnd = target_hwnd;

    if (WgcCaptureSessions* wgc_sessions = shared_wgc_sessions()) {
        wxImage     top_img;
        std::string wgc_err;
        if (wgc_sessions->capture(top_hwnd, top_img, wgc_err)) {
            if (top_hwnd == target_hwnd) {
                out = std::move(top_img);
                composite_visible_popups(target_hwnd, top_hwnd, out);
                return true;
            }
            POINT top_origin{};
            POINT child_origin{};
            RECT  child_rc{};
            if (ClientToScreen(top_hwnd, &top_origin) && ClientToScreen(target_hwnd, &child_origin) &&
                GetClientRect(target_hwnd, &child_rc) && child_rc.right > 0 && child_rc.bottom > 0) {
                const int rx = std::max(0, int(child_origin.x - top_origin.x));
                const int ry = std::max(0, int(child_origin.y - top_origin.y));
                const int rw = std::min(int(child_rc.right), top_img.GetWidth() - rx);
                const int rh = std::min(int(child_rc.bottom), top_img.GetHeight() - ry);
                if (rw > 0 && rh > 0) {
                    out = top_img.GetSubImage(wxRect(rx, ry, rw, rh));
                    if (out.IsOk()) {
                        composite_visible_popups(target_hwnd, top_hwnd, out);
                        return true;
                    }
                    return false;
                }
            }
        } else if (!wgc_err.empty()) {
            BOOST_LOG_TRIVIAL(warning) << "MCP WGC capture failed (" << wgc_err << "); falling back to PrintWindow";
        }
    }

    if (!print_window_fallback(target_hwnd, out, err))
        return false;
    composite_visible_popups(target_hwnd, top_hwnd, out);
    return true;
}

}}} // namespace Slic3r::GUI::Mcp

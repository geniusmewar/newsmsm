/*======================================================================
  erpSchoolMobile - Login Dialog Box (Separate File)
  File: st/js/erpSchoolMobile-login-dialog.js
  
  Purpose:
  - Show error / success / failed messages in a dialog box on
    http://127.0.0.1:8000/erpSchoolMobile/login/
  - Detect the OS/platform the web application is running on:
    Windows, Linux, Android, iOS, macOS
  - Show platform info inside every dialog box
  ======================================================================*/

(function ($) {
    "use strict";

    /*------------------------------------------------------------------
      Detect operating system from navigator.userAgent / platform
    ------------------------------------------------------------------*/
    function erpDetectOS() {
        var ua = navigator.userAgent || "";
        var platform = navigator.platform || "";
        var osName = "Unknown";
        var osFull = "Unknown Platform";

        if (/android/i.test(ua)) {
            var m = ua.match(/Android\s+([\d._]+)/);
            osName = "Android";
            osFull = "Android" + (m ? " " + m[1] : "");
        } else if (/iPad|iPhone|iPod/.test(ua) || (platform === "MacIntel" && navigator.maxTouchPoints > 1)) {
            osName = "iOS";
            osFull = "iOS";
        } else if (/Macintosh|MacIntel|MacPPC|Mac68K/.test(platform) || /Macintosh/.test(ua)) {
            osName = "macOS";
            osFull = "macOS";
        } else if (/Win32|Win64|Windows|WinCE/.test(platform)) {
            osName = "Windows";
            osFull = "Windows";
        } else if (/Linux/.test(platform) || /Linux/.test(ua)) {
            osName = "Linux";
            osFull = "Linux";
        }

        return { name: osName, full: osFull, platform: platform };
    }

    /*------------------------------------------------------------------
      Map Django message tag -> dialog type
      error/failed/danger -> error
      success -> success
    ------------------------------------------------------------------*/
    function erpDialogType(tag) {
        var t = String(tag || "").toLowerCase();
        if (t === "success") return "success";
        if (t === "error" || t === "failed" || t === "danger") return "error";
        if (t === "warning") return "warning";
        return "info";
    }

    /*------------------------------------------------------------------
      Inject dialog styles into <head> (keeps everything in this file)
    ------------------------------------------------------------------*/
    function erpInjectStyles() {
        if (document.getElementById("erp-login-dialog-styles")) return;
        var css = [
            "#erp-login-dialog { display: none; }",
            ".erp-dialog-body { display: flex; align-items: flex-start; gap: 12px; padding: 16px 16px 12px 16px; }",
            ".erp-dialog-icon { flex: 0 0 auto; margin-top: 3px; font-size: 26px; }",
            ".erp-icon-success { color: #22c55e; }",
            ".erp-icon-error { color: #ef4444; }",
            ".erp-icon-warning { color: #f59e0b; }",
            ".erp-icon-info { color: #38bdf8; }",
            ".erp-dialog-content { flex: 1 1 auto; line-height: 1.55; font-size: 14px; color: #f1f5f9; word-wrap: break-word; }",
            ".erp-os-line { margin-top: 10px; padding-top: 8px; border-top: 1px solid #334155; font-size: 12.5px; color: #94a3b8; }",
            ".erp-os-line b { color: #fff; }",
            ".erp-dialog-ok { background: linear-gradient(135deg, #3949ab, #00838f); color: #fff; border: 1px solid #00bcd4; border-radius: 8px; padding: 6px 16px; font-weight: 600; width: auto; }",
            ".erp-dialog-success .ui-dialog-titlebar { background: #166534 !important; border-bottom: 1px solid #22c55e !important; }",
            ".erp-dialog-error .ui-dialog-titlebar { background: #7f1d1d !important; border-bottom: 1px solid #ef4444 !important; }",
            ".erp-dialog-warning .ui-dialog-titlebar { background: #713f12 !important; border-bottom: 1px solid #f59e0b !important; }",
            ".erp-dialog-info .ui-dialog-titlebar { background: #172554 !important; border-bottom: 1px solid #38bdf8 !important; }",
            ".erp-dialog-success .ui-dialog-buttonpane { border-top: 1px solid #166534; }",
            ".erp-dialog-error .ui-dialog-buttonpane { border-top: 1px solid #7f1d1d; }"
        ].join("\n");
        var style = document.createElement("style");
        style.id = "erp-login-dialog-styles";
        style.type = "text/css";
        style.appendChild(document.createTextNode(css));
        document.head.appendChild(style);
    }

    /*------------------------------------------------------------------
      Show a single login dialog box (error / success / failed / info)
    ------------------------------------------------------------------*/
    window.erpShowLoginDialog = function (type, message, options) {
        erpInjectStyles();

        var opts = $.extend({
            title: null,
            autoOpen: true,
            modal: true,
            resizable: false,
            width: Math.min(380, $(window).width() - 32),
            dialogClass: "erp-login-dialog",
            showOS: true,
            onClose: null
        }, options || {});

        var os = erpDetectOS();
        var osHtml = opts.showOS
            ? "<div class=\"erp-os-line\"><i class=\"fas fa-desktop\"></i> <b>Platform:</b> " + os.full + " <span style=\"color:#64748b;\">(" + os.name + ")</span></div>"
            : "";

        var iconHtml = "";
        if (type === "success") iconHtml = "<i class=\"fas fa-check-circle erp-icon-success\"></i>";
        else if (type === "error") iconHtml = "<i class=\"fas fa-exclamation-circle erp-icon-error\"></i>";
        else if (type === "warning") iconHtml = "<i class=\"fas fa-exclamation-triangle erp-icon-warning\"></i>";
        else iconHtml = "<i class=\"fas fa-info-circle erp-icon-info\"></i>";

        var titleMap = {
            success: "Login Success",
            error: "Login Failed",
            warning: "Warning",
            info: "Notice"
        };
        var title = opts.title || titleMap[type] || "Notice";

        // Remove any old dialog, then create a fresh one
        $("#erp-login-dialog").remove();
        var $dlg = $("<div id=\"erp-login-dialog\" class=\"erp-hidden\"></div>").appendTo(document.body);

        $dlg.html(
            "<div class=\"erp-dialog-body\">" +
            "  <div class=\"erp-dialog-icon\">" + iconHtml + "</div>" +
            "  <div class=\"erp-dialog-content\">" +
            "    <div style=\"white-space:pre-wrap;\">" + $("<div>").text(message).html() + "</div>" +
            osHtml +
            "  </div>" +
            "</div>"
        );
        $dlg.addClass("erp-dialog-" + type);

        $dlg.dialog({
            autoOpen: opts.autoOpen,
            modal: opts.modal,
            resizable: opts.resizable,
            width: opts.width,
            dialogClass: opts.dialogClass + " erp-dialog-" + type,
            title: title,
            open: function () {
                $(".ui-dialog-titlebar").css("color", "#fff");
                setTimeout(function () { $(".erp-dialog-ok").focus(); }, 50);
            },
            buttons: [
                {
                    text: "OK",
                    class: "erp-dialog-ok",
                    click: function () {
                        $(this).dialog("close");
                        if (typeof opts.onClose === "function") opts.onClose();
                    }
                }
            ]
        });
    };

    /*------------------------------------------------------------------
      Convenience wrappers
    ------------------------------------------------------------------*/
    window.erpShowLoginSuccess = function (msg, opts) {
        window.erpShowLoginDialog("success", msg, opts);
    };
    window.erpShowLoginError = function (msg, opts) {
        window.erpShowLoginDialog("error", msg, opts);
    };
    window.erpShowLoginFailed = function (msg, opts) {
        window.erpShowLoginDialog("error", msg, opts);
    };

    /*------------------------------------------------------------------
      Show all Django messages passed from the template
    ------------------------------------------------------------------*/
    window.erpShowLoginMessages = function (messages) {
        if (!Array.isArray(messages) || messages.length === 0) return;
        messages.forEach(function (m) {
            var type = erpDialogType(m && m.tag ? m.tag : "info");
            window.erpShowLoginDialog(type, m.text || m.msg || String(m), { title: m.title || null });
        });
    };

    /*------------------------------------------------------------------
      Auto init on document ready
    ------------------------------------------------------------------*/
    $(function () {
        var os = erpDetectOS();
        console.log("[erpSchoolMobile-login-dialog] Platform detected: " + os.full);

        // Auto-show error/success/failed messages from Django (dialog box)
        if (window.__ERP_LOGIN_MESSAGES__ && window.__ERP_LOGIN_MESSAGES__.length) {
            window.erpShowLoginMessages(window.__ERP_LOGIN_MESSAGES__);
        }
    });

})(jQuery);

(function () {
    if (window.__ERP_LOGIN_DISABLE_AUTO_DIALOG__) {
        return;
    }

    function formatDialogText(msg) {
        return String(msg || "").trim();
    }

    window.erpFormatLoginMessage = formatDialogText;
})();
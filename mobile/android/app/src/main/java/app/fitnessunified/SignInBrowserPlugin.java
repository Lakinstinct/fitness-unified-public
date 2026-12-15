package app.fitnessunified;

import android.app.KeyguardManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Signing in with a passkey, and with anything else the server's own sign-in page offers.
 *
 * Why a browser and not the WebView: a passkey belongs to a domain. Inside the app the page runs at
 * https://localhost, which is not the server's domain, so the WebView can never answer a WebAuthn
 * challenge for that server. A Custom Tab is the system browser: the page keeps the server's real
 * origin, Chrome runs the passkey prompt with the credential the user already has for that server,
 * and the server sends the app back through fitnessunified://, which the manifest hands to
 * MainActivity and Capacitor passes to the page as an appUrlOpen event.
 *
 * Native passkeys through Android's Credential Manager would keep the user in the app, but they
 * need the server to publish /.well-known/assetlinks.json naming this app's package and its
 * signing certificate, and a debug build's certificate changes on every machine and every CI run.
 * That is written up in docs/mobile/sign-in-modes.md; until a stable signing key exists, the
 * browser is the route that works.
 *
 * Usage from JS:
 *   const B = registerPlugin('SignInBrowser')
 *   const modes = await B.modes()          // what this phone can do
 *   await B.open({ url: 'https://server/sign-in?return=fitnessunified%3A%2F%2Fauth%2Fcallback' })
 *   App.addListener('appUrlOpen', ({ url }) => ...)   // the way back
 */
@CapacitorPlugin(name = "SignInBrowser")
public class SignInBrowserPlugin extends Plugin {

    /** What this phone can actually do, so the page shows only buttons that will work. */
    @PluginMethod
    public void modes(PluginCall call) {
        Context ctx = getContext();
        KeyguardManager km = (KeyguardManager) ctx.getSystemService(Context.KEYGUARD_SERVICE);
        JSObject out = new JSObject();
        out.put("browser", hasBrowser(ctx));
        // A Custom Tab needs a browser that handles the session extra; every Chrome-family browser
        // and Samsung Internet do, and the intent below still opens a plain browser tab elsewhere.
        out.put("customTabs", hasBrowser(ctx));
        // Passkeys are unlocked by the device credential, so a phone with no lock has none to offer.
        out.put("deviceSecure", km != null && km.isDeviceSecure());
        // Credential Manager exists from Android 14 / Play services 23.40; native passkeys still
        // need the server's assetlinks.json, so the app does not claim them yet.
        out.put("credentialManager", Build.VERSION.SDK_INT >= 34);
        out.put("nativePasskeys", false);
        out.put("returnScheme", "fitnessunified");
        call.resolve(out);
    }

    /** Opens the server's own sign-in page in the system browser. The answer comes back as appUrlOpen. */
    @PluginMethod
    public void open(PluginCall call) {
        String raw = call.getString("url", "");
        Uri uri = Uri.parse(raw);
        String scheme = uri.getScheme();
        if (!"https".equals(scheme) && !"http".equals(scheme)) {
            call.reject("not a web address", "failed");
            return;
        }
        Intent intent = new Intent(Intent.ACTION_VIEW, uri);
        intent.addCategory(Intent.CATEGORY_BROWSABLE);
        // Asks a supporting browser for a Custom Tab, which keeps the user in the app's task and
        // shares the browser's passkey store. A browser without them opens an ordinary tab.
        Bundle extras = new Bundle();
        extras.putBinder("android.support.customtabs.extra.SESSION", null);
        intent.putExtras(extras);
        try {
            getActivity().startActivity(intent);
        } catch (ActivityNotFoundException e) {
            call.reject("no browser on this phone", "failed");
            return;
        }
        JSObject out = new JSObject();
        out.put("opened", true);
        call.resolve(out);
    }

    private static boolean hasBrowser(Context ctx) {
        Intent probe = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com"));
        probe.addCategory(Intent.CATEGORY_BROWSABLE);
        return ctx.getPackageManager().resolveActivity(probe, PackageManager.MATCH_DEFAULT_ONLY) != null;
    }
}

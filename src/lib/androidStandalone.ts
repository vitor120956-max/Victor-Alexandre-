export interface AppLocation {
  hostname: string;
  pathname: string;
}

/** True only for the APK's bundled WebView origin, never a normal browser page. */
export function isBundledAndroidUi(location: AppLocation | null | undefined): boolean {
  return location?.hostname === 'appassets.androidplatform.net'
    && location.pathname.startsWith('/assets/jarvis/');
}

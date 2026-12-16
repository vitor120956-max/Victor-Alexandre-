package com.vitoralexandre.jarvis;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.UriPermission;
import android.database.Cursor;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.DocumentsContract;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.FileNotFoundException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;

/**
 * Narrow Storage Access Framework bridge for manually syncing encrypted JARVIS
 * snapshots into one user-selected Drive folder. It never gets a Google token
 * and cannot browse files outside the persisted folder grant.
 */
public final class NativeDriveStorageBridge {
    static final int REQUEST_PICK_DRIVE_FOLDER = 7316;
    static final int REQUEST_CREATE_DRIVE_FOLDER = 7317;
    private static final String PREF_FOLDER = "drive-sync-tree-uri";
    private static final String PREF_FOLDER_DOCUMENT_ID = "drive-sync-folder-document-id";
    static final String SYNC_FOLDER_NAME = "JARVIS-SYNC-TEST";
    private static final int MAX_BYTES = 8 * 1024 * 1024;
    private static final String DATA_FILE = "jarvis-shared-data.enc";
    private static final String VAULT_FILE = "jarvis-shared-vault.enc";

    private final MainActivity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());

    NativeDriveStorageBridge(MainActivity activity, WebView webView) {
        this.activity = activity;
        this.webView = webView;
    }

    private boolean trustedLocalPage() {
        String url = webView == null ? null : webView.getUrl();
        return url != null && url.startsWith("https://appassets.androidplatform.net/assets/jarvis/");
    }

    private Uri selectedTree() {
        if (!trustedLocalPage()) return null;
        String saved = activity.getSharedPreferences(MainActivity.PREFS, Activity.MODE_PRIVATE)
                .getString(PREF_FOLDER, "");
        if (saved.isEmpty()) return null;
        try {
            Uri uri = Uri.parse(saved);
            for (UriPermission permission : activity.getContentResolver().getPersistedUriPermissions()) {
                if (permission.getUri().equals(uri) && permission.isReadPermission() && permission.isWritePermission()) {
                    return uri;
                }
            }
        } catch (RuntimeException ignored) {
            // A revoked provider grant is treated as disconnected.
        }
        return null;
    }

    private String selectedFolderDocumentId(Uri tree) {
        String saved = activity.getSharedPreferences(MainActivity.PREFS, Activity.MODE_PRIVATE)
                .getString(PREF_FOLDER_DOCUMENT_ID, "");
        return saved.isEmpty() ? DocumentsContract.getTreeDocumentId(tree) : saved;
    }

    @JavascriptInterface
    public boolean available() {
        return trustedLocalPage();
    }

    @JavascriptInterface
    public boolean hasFolder() {
        return selectedTree() != null;
    }

    @JavascriptInterface
    public String folderLabel() {
        Uri tree = selectedTree();
        if (tree == null) return "";
        try {
            Uri root = DocumentsContract.buildDocumentUriUsingTree(tree, selectedFolderDocumentId(tree));
            String[] columns = {DocumentsContract.Document.COLUMN_DISPLAY_NAME};
            try (Cursor cursor = activity.getContentResolver().query(root, columns, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) return cursor.getString(0);
            }
        } catch (RuntimeException ignored) { }
        return "Pasta Drive selecionada";
    }

    @JavascriptInterface
    public void chooseFolder() {
        openFolderPicker(REQUEST_PICK_DRIVE_FOLDER);
    }

    @JavascriptInterface
    public void chooseParentAndCreateSyncFolder() {
        openFolderPicker(REQUEST_CREATE_DRIVE_FOLDER);
    }

    private void openFolderPicker(int requestCode) {
        if (!trustedLocalPage()) return;
        main.post(() -> {
            try {
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                        | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                        | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                        | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
                activity.startActivityForResult(intent, requestCode);
            } catch (RuntimeException error) {
                dispatchFolderChanged(false, "O seletor de pastas não está disponível neste aparelho.");
            }
        });
    }

    void onFolderPickerResult(int requestCode, int resultCode, Intent data) {
        boolean connected = false;
        String message = "Seleção cancelada; a pasta vinculada não mudou.";
        if (resultCode == Activity.RESULT_OK && data != null && data.getData() != null) {
            Uri chosen = data.getData();
            if (!"com.google.android.apps.docs.storage".equals(chosen.getAuthority())) {
                dispatchFolderChanged(false, "Escolha uma pasta dentro do provedor Google Drive, não no armazenamento local.");
                return;
            }
            int flags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            boolean createdGrant = false;
            try {
                if ((flags & Intent.FLAG_GRANT_READ_URI_PERMISSION) == 0
                        || (flags & Intent.FLAG_GRANT_WRITE_URI_PERMISSION) == 0) {
                    throw new SecurityException("O provedor não concedeu leitura e gravação.");
                }
                boolean grantAlreadyPersisted = false;
                for (UriPermission permission : activity.getContentResolver().getPersistedUriPermissions()) {
                    if (permission.getUri().equals(chosen)) {
                        grantAlreadyPersisted = true;
                        break;
                    }
                }
                activity.getContentResolver().takePersistableUriPermission(chosen, flags);
                createdGrant = !grantAlreadyPersisted;
                String parentId = DocumentsContract.getTreeDocumentId(chosen);
                String folderId = requestCode == REQUEST_CREATE_DRIVE_FOLDER
                        ? createOrFindSyncFolder(chosen, parentId)
                        : parentId;
                saveSelectedFolder(chosen, folderId);
                connected = true;
                message = requestCode == REQUEST_CREATE_DRIVE_FOLDER
                        ? "Pasta JARVIS-SYNC-TEST criada ou reutilizada no local escolhido. Selecione-a também no PC."
                        : "Pasta autorizada neste aparelho. O JARVIS só acessa os dois arquivos cifrados de sincronização nela.";
            } catch (RuntimeException error) {
                if (createdGrant) {
                    try {
                        activity.getContentResolver().releasePersistableUriPermission(chosen,
                                Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                    } catch (RuntimeException ignored) { }
                }
                message = requestCode == REQUEST_CREATE_DRIVE_FOLDER
                        ? "Não foi possível criar a pasta no local escolhido. Verifique se o provedor Drive permite criar pastas e tente selecionar Meu Drive."
                        : "Não foi possível guardar a permissão da pasta. Escolha uma pasta de um provedor que permita leitura e gravação.";
            }
        }
        dispatchFolderChanged(connected, message);
    }

    private String createOrFindSyncFolder(Uri tree, String parentId) {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        String[] columns = {DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE};
        String foundId = null;
        try (Cursor cursor = activity.getContentResolver().query(children, columns, null, null, null)) {
            if (cursor == null) throw new IllegalStateException("Não consegui listar a pasta escolhida.");
            while (cursor.moveToNext()) {
                if (!SYNC_FOLDER_NAME.equals(cursor.getString(1))) continue;
                if (!DocumentsContract.Document.MIME_TYPE_DIR.equals(cursor.getString(2))) continue;
                if (foundId != null) throw new IllegalStateException("Há mais de uma pasta de sincronização com esse nome.");
                foundId = cursor.getString(0);
                if (foundId == null || foundId.isEmpty()) throw new IllegalStateException("A pasta existente não tem um identificador válido.");
            }
        }
        if (foundId != null) return foundId;
        Uri parent = DocumentsContract.buildDocumentUriUsingTree(tree, parentId);
        try {
            Uri created = DocumentsContract.createDocument(activity.getContentResolver(), parent,
                    DocumentsContract.Document.MIME_TYPE_DIR, SYNC_FOLDER_NAME);
            if (created == null) throw new IllegalStateException("O provedor não criou a pasta.");
            String createdId = DocumentsContract.getDocumentId(created);
            if (createdId == null || createdId.isEmpty()) throw new IllegalStateException("O provedor não devolveu o identificador da pasta.");
            return createdId;
        } catch (FileNotFoundException error) {
            throw new IllegalStateException("O provedor não encontrou o local escolhido para criar a pasta.", error);
        }
    }

    private void saveSelectedFolder(Uri tree, String folderId) {
        SharedPreferences prefs = activity.getSharedPreferences(MainActivity.PREFS, Activity.MODE_PRIVATE);
        String previous = prefs.getString(PREF_FOLDER, "");
        prefs.edit().putString(PREF_FOLDER, tree.toString()).putString(PREF_FOLDER_DOCUMENT_ID, folderId).apply();
        if (!previous.isEmpty() && !previous.equals(tree.toString())) {
            try {
                activity.getContentResolver().releasePersistableUriPermission(Uri.parse(previous),
                        Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } catch (RuntimeException ignored) { }
        }
    }

    @JavascriptInterface
    public String readFileBase64(String name) {
        if (!allowedName(name)) return result(false, "Nome de arquivo não permitido.", "");
        Uri tree = selectedTree();
        if (tree == null) return result(false, "Escolha uma pasta do Drive primeiro.", "");
        try {
            Uri file = findFile(tree, name);
            if (file == null) return result(true, "not-found", "");
            try (InputStream input = activity.getContentResolver().openInputStream(file);
                 ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                if (input == null) return result(false, "O provedor não abriu o arquivo.", "");
                byte[] chunk = new byte[16 * 1024];
                int read;
                while ((read = input.read(chunk)) != -1) {
                    if (output.size() + read > MAX_BYTES) return result(false, "O arquivo cifrado excede 8 MiB.", "");
                    output.write(chunk, 0, read);
                }
                return result(true, "ok", Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP));
            }
        } catch (Exception error) {
            return result(false, "Não consegui ler o arquivo cifrado da pasta selecionada.", "");
        }
    }

    @JavascriptInterface
    public String writeFileBase64(String name, String encoded) {
        if (!allowedName(name)) return result(false, "Nome de arquivo não permitido.", "");
        if (encoded == null || encoded.length() > (MAX_BYTES * 4L / 3L) + 16) {
            return result(false, "O arquivo cifrado está vazio ou excede 8 MiB.", "");
        }
        Uri tree = selectedTree();
        if (tree == null) return result(false, "Escolha uma pasta do Drive primeiro.", "");
        try {
            byte[] bytes = Base64.decode(encoded, Base64.DEFAULT);
            if (bytes.length == 0 || bytes.length > MAX_BYTES) {
                return result(false, "O arquivo cifrado está vazio ou excede 8 MiB.", "");
            }
            Uri file = findFile(tree, name);
            Uri root = DocumentsContract.buildDocumentUriUsingTree(tree, selectedFolderDocumentId(tree));
            if (file == null) file = DocumentsContract.createDocument(activity.getContentResolver(), root,
                    "application/octet-stream", name);
            if (file == null) return result(false, "O provedor não conseguiu criar o arquivo de sincronização.", "");
            try (OutputStream output = activity.getContentResolver().openOutputStream(file, "wt")) {
                if (output == null) return result(false, "O provedor não abriu o arquivo para gravação.", "");
                output.write(bytes);
                output.flush();
            }
            return result(true, "ok", "");
        } catch (Exception error) {
            return result(false, "Não consegui gravar o arquivo cifrado na pasta selecionada.", "");
        }
    }

    private Uri findFile(Uri tree, String wantedName) {
        String rootId = selectedFolderDocumentId(tree);
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, rootId);
        String[] columns = {DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME};
        Uri found = null;
        try (Cursor cursor = activity.getContentResolver().query(children, columns, null, null, null)) {
            if (cursor == null) throw new IllegalStateException("Folder listing unavailable");
            while (cursor.moveToNext()) {
                String name = cursor.getString(1);
                if (!wantedName.equals(name)) continue;
                if (found != null) throw new IllegalStateException("Duplicate sync files");
                found = DocumentsContract.buildDocumentUriUsingTree(tree, cursor.getString(0));
            }
        }
        return found;
    }

    private boolean allowedName(String name) {
        return DATA_FILE.equals(name) || VAULT_FILE.equals(name);
    }

    private String result(boolean ok, String message, String data) {
        try {
            JSONObject json = new JSONObject().put("ok", ok).put("message", message);
            if (!data.isEmpty()) json.put("data", data);
            return json.toString();
        } catch (Exception ignored) {
            return "{\"ok\":false,\"message\":\"Erro nativo.\"}";
        }
    }

    private void dispatchFolderChanged(boolean connected, String message) {
        String safeMessage = JSONObject.quote(message);
        main.post(() -> {
            if (webView != null) {
                webView.evaluateJavascript("window.dispatchEvent(new CustomEvent('jarvis-drive-folder-changed',{detail:{connected:"
                        + connected + ",message:" + safeMessage + "}}));", null);
            }
        });
    }
}

/**
 * @param {string} title
 */
async function getFilesApi(title) {
    // Use URLSearchParams instead of jQuery.param to reduce jQuery dependency
    const params = new URLSearchParams({ title });
    const url = `${window.location.origin}/ncc_to_c/apis/get_text.php?${params.toString()}`;

    try {
        const response = await fetch(url);

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.text();

        // Use a non-greedy match (.*?) with case-insensitive flag (i) to avoid over-matching across multiple lines/files
        const matches = data.match(/File:.*?\.(?:jpg|jpeg|png|gif)/gi);
        const files = matches ?? [];

        console.log(`Found ${files.length} files`);
        $("#filescount").text(`Files: (${files.length})`);

        return files;
    } catch (error) {
        console.error("Failed to fetch files:", error);
        $("#filescount").text("Files: (Error)");
        return [];
    }
}

async function getFiles() {
    const $loader = $("#load_files");
    const $filesTextarea = $("#files");
    const title = String($("#title").val() ?? "").trim();

    if (!title) {
        $filesTextarea.val("");
        $("#filescount").text("Files: (0)");
        return;
    }

    $loader.show();

    try {
        const files = await getFilesApi(title);
        $filesTextarea.val(files.join("\n"));
    } finally {
        // Always hide the loader whether the request succeeds or fails
        $loader.hide();
    }
}

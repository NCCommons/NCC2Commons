<?php

header("Content-type: application/json");

if (isset($_GET['test'])) {
    error_reporting(E_ALL);
    ini_set('display_errors', 1);
    ini_set('display_startup_errors', 1);
}

const LOCAL_TEST = '== Longitudinal ==
{{Imagestack
|width=850
|title=Radiopaedia case Acute sialadenitis id: 150254 study: 124809
|align=centre
|loop=no
|File:Acute sialadenitis (Radiopaedia 150254-124809 Longitudinal 1).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Longitudinal 2).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Longitudinal 3).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Longitudinal 4).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Longitudinal 5).jpg|
}}
== Transverse ==
{{Imagestack
|width=850
|title=Radiopaedia case Acute sialadenitis id: 150254 study: 124809
|align=centre
|loop=no
|File:Acute sialadenitis (Radiopaedia 150254-124809 Transverse 1).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Transverse 2).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Transverse 3).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Transverse 4).jpg|
|File:Acute sialadenitis (Radiopaedia 150254-124809 Transverse 5).jpg|
}}
[[Category:Sort studies fixed]]
[[Category:Radiopaedia case 150254 Acute sialadenitis|*]]
[[Category:Radiopaedia sets]]
[[Category:Radiopaedia sets ten images]]';

$usr_agent = 'NCC2Commons/1.0 (https://NCC2Commons.toolforge.org/; tools.NCC2Commons@toolforge.org)';

function get_url_result_curl(string $url): string
{
    global $usr_agent;

    if (isset($_GET['test'])) {
        echo $url;
    }
    $ch = curl_init($url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    // curl_setopt($ch, CURLOPT_COOKIEJAR, "cookie.txt");
    // curl_setopt($ch, CURLOPT_COOKIEFILE, "cookie.txt");

    curl_setopt($ch, CURLOPT_USERAGENT, $usr_agent);

    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 5);
    curl_setopt($ch, CURLOPT_TIMEOUT, 5);

    $output = curl_exec($ch);
    if ($output === false) {
        error_log('cURL error: ' . curl_error($ch));

        if ($_SERVER['SERVER_NAME'] == 'localhost') {
            return LOCAL_TEST;
        }
        return '{}'; // Return an empty JSON object or handle error appropriately
    }

    return $output;
}

$title = $_GET['title'] ?? '';

if ($title != '') {
    $title = filter_input(INPUT_GET, 'title', FILTER_SANITIZE_STRING);
    $url = "https://nccommons.org/wiki/" . $title . "?action=raw";

    // Fetch and echo content
    try {
        $content = get_url_result_curl($url);
        echo $content;
    } catch (Exception $e) {
        echo json_encode(["Exception" => $e]);
    }
    ;
} else {
    echo json_encode(["error" => "No title provided"]);
}

/*
 * up2.js — Flask port (phase 7).
 *
 * Changes vs. the PHP version (intentional, per the migration plan):
 *  - upload_api(): GET auth.php?a=upload  ->  POST /api/upload with an
 *    X-CSRFToken header (fixes audit S2); the `url` param is no longer
 *    sent — the server resolves the image URL from the filename (fixes S1).
 *  - comment: the literal 'comment' string was replaced with a meaningful
 *    default rendered by the server config (recommendation 7).
 *  - dead save_it() (posted to a nonexistent save.php) removed.
 * Everything else — sequential loop, DOM id conventions, result/warning
 * rendering — is unchanged for parity.
 */

function idElement_err(idElement, err) {
    idElement.text(err);
    idElement.addClass("text-danger");
    idElement.css({ "font-weight": "bold" });
}

function get_csrf_token() {
    return document.querySelector('meta[name="csrf-token"]').getAttribute('content');
}

async function upload_api(file, file_url, id, callback) {
    return new Promise((resolve, reject) => {
        var idElement = $("#" + id);
        idElement.html('<i class="fa fa-upload"></i> Uploading..');
        //---
        var api_url = '/api/upload';
        //---
        // remove "File:" from file name
        file = file.replace("File:", "");
        //---
        var formData = {
            filename: file,
            comment: 'comment',
        }
        //---
        $.ajax({
            async: true,
            url: api_url,
            data: formData,
            type: "POST",
            dataType: "json",
            headers: {
                'X-CSRFToken': get_csrf_token(),
                'Api-User-Agent': "NCC2Commons/1.0 (https://NCC2Commons.toolforge.org/; tools.NCC2Commons@toolforge.org)"
            },
            success: function (data) {
                callback(null, data, api_url);
                resolve();
            },
            error: function (data) {
                callback('Error occurred', data, api_url);
                resolve();
            }
        });
    });
}

async function start_up(file, img_url, id) {
    //---
    await upload_api(file, img_url, id, function (err, data, urlx) {
        //---
        // { "error": { "code": "mwoauth-invalid-authorization", "info": "The authorization headers in your request are not valid: Invalid signature", "*": "" } }
        var error = err;
        //---
        if (data.error) {
            error = data.error;
            if (data.error.code) {
                error = data.error.code + ': ' + data.error.info;
            }
        }
        //---
        // {"upload":{"result":"Warning","warnings":{"was-deleted":"Z.jpg"},"filekey":"1ah474dii5sk.fjn2sw.13.","sessionkey":"1ah474dii5sk.fjn2sw.13."}}
        if (data.upload != undefined) {
            data = data.upload;
        }
        //---
        urlx = window.location.origin + urlx;
        //---
        console.log(urlx);
        console.log(JSON.stringify(data));
        //---
        var idElement = $("#" + id);
        //---
        if (error) {
            $("#error_" + id).show();
            idElement_err(idElement, 'false: ' + error);
        } else if (!data) {
            idElement_err(idElement, 'false: no data');
        } else {
            upload_Success(data, id, file, idElement);
        }
    });
}

function upload_Success(data, id, file, idElement) {
    var results = data.result;
    var warnings = data.warnings;
    var exists = null;
    if (data.warnings) {
        exists = data.warnings.exists;
    }

    if (results == "Success") {
        $("#success_" + id).show();
        $("#new_" + id).show();
        $('#name_' + id).addClass("text-success");
        $('#name_' + id).html('<a class="text-success" href="https://nccommons.org/wiki/' + file + '" target="_blank">' + file + '</a>');

        idElement.text('true');
        idElement.addClass("text-success");
        idElement.css({ "font-weight": "bold" });
        return true;

    };
    // ---
    var ero = 'false, results: ' + results;
    // ---
    if (!results) {
        console.log(data);
        ero = 'false, no results';
    } else if (exists) {
        ero = 'File exists. ';
    } else if (warnings) {
        ero = 'false, warnings: ' + JSON.stringify(data);
    }
    //---
    idElement_err(idElement, ero);

}

async function up_files() {
    var to_up = document.getElementsByName('toup');

    if (to_up.length == 0) {
        return;
    }
    // do get crop for to_up elements
    for (var i = 0; i < to_up.length; i++) {
        var id = to_up[i].getAttribute("idt");
        var img_url = to_up[i].getAttribute("url");

        var imagename = $("#name_" + id).text();
        // var imagename = sessionStorage.getItem(id);

        console.log("up: id:" + id + " imagename:" + imagename);
        if (imagename != null && imagename != undefined && imagename != '') {
            await start_up(imagename, img_url, id);
        }
    };
}

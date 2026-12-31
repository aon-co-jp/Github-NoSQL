<?php
// Copy to "nosql-admin-config.php" in the folder ABOVE the public web folder, then edit.
// Never commit the edited file.
return array(
    'emails'  => array('you@example.com'),          // IDs that may log in (more can be added after login)
    'from'    => 'no-reply@example.com',            // sender address of your own domain
    'owner'   => 'YOUR-GITHUB-NAME',
    'index'   => 'SecretNoSQL-Index',               // private repository that holds data/catalog.jsonl
    'token'   => 'github_pat_...',                  // read only (Contents: Read) token
    'part_bytes' => 90000000,                       // same value as config.json
);

<?php
// Copy to config.php and edit. Keep config.php only on your server (never in a public repository).
return array(
    'admin_email' => 'you@example.com',   // first administrator; more can be added after logging in
    'mail_from'   => 'no-reply@example.com', // an address of your own domain
    'owner'       => 'YOUR-GITHUB-NAME',
    'token'       => '',                  // read-only GitHub token (Contents: Read) for the private repositories
    'local_dirs'  => array(),             // also list files of these server folders, e.g. array('/home/.../pdf')
    'cache_bytes' => 500 * 1024 * 1024,   // temporary copies of files fetched from GitHub
);

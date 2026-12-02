package com.aaronhktan.cantonesedictionary.ui.components.settings

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBackIosNew
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.MailOutline
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController
import androidx.navigation.compose.rememberNavController
import com.aaronhktan.cantonesedictionary.BuildConfig
import com.aaronhktan.cantonesedictionary.R
import com.aaronhktan.cantonesedictionary.ui.theme.CantoneseDictionaryTheme

@Composable
fun AboutScreen(navController: NavController, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.padding(dimensionResource(R.dimen.content_padding)),
        verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.content_padding)),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            IconButton(onClick = {
                navController.popBackStack()
            }) {
                Icon(
                    imageVector = Icons.Filled.ArrowBackIosNew,
                    contentDescription = "Return to all settings",
                )
            }
        }


        LazyColumn(
            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            item {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Image(
                        painter = painterResource(R.drawable.icon),
                        contentDescription = "App icon",
                        modifier = Modifier.width(150.dp)
                    )
                    Spacer(Modifier.size(16.dp))
                    Text(
                        text = "Jyut Dictionary",
                        textAlign = TextAlign.Center,
                        style = MaterialTheme.typography.displaySmall,
                    )
                    Text(
                        text = "Version ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})",
                        color = MaterialTheme.colorScheme.secondary,
                        textAlign = TextAlign.Center,
                        style = MaterialTheme.typography.labelLarge,
                    )
                    Text(
                        text = "A free, open-source, offline-first Cantonese dictionary.",
                        textAlign = TextAlign.Center,
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }

            item {
                Spacer(Modifier.size(4.dp))
            }

            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(dimensionResource(R.dimen.content_padding)),
                        horizontalArrangement = Arrangement.spacedBy(
                            dimensionResource(R.dimen.row_spacing),
                        ),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Spacer(Modifier.weight(1f))
                        Image(
                            painter = painterResource(R.drawable.personal_icon),
                            contentDescription = "Developer icon",
                            modifier = Modifier.width(75.dp)
                        )
                        Text(text = "Made with ❤︎ by Aaron Tan")
                        Spacer(Modifier.weight(1f))
                    }
                }
            }

            item {
                Spacer(Modifier.size(4.dp))
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(IntrinsicSize.Max),
                    horizontalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.row_spacing))
                ) {
                    val uriHandler = LocalUriHandler.current
                    Button(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                        onClick = { uriHandler.openUri("https://jyutdictionary.com") },
                        shape = ButtonDefaults.squareShape
                    ) {
                        Column(
                            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Language,
                                contentDescription = "Globe icon",
                                tint = MaterialTheme.colorScheme.onPrimary
                            )
                            Text(
                                text = "Visit website",
                                textAlign = TextAlign.Center,
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                    }
                    Button(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                        onClick = { uriHandler.openUri("https://github.com/aaronhktan/jyut-dict") },
                        shape = ButtonDefaults.squareShape
                    ) {
                        Column(
                            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Code,
                                contentDescription = "Code icon",
                                tint = MaterialTheme.colorScheme.onPrimary
                            )
                            Text(
                                text = "GitHub repo",
                                textAlign = TextAlign.Center,
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                    }
                    Button(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                        onClick = { uriHandler.openUri("mailto:help@jyutdictionary.com") },
                        shape = ButtonDefaults.squareShape
                    ) {
                        Column(
                            verticalArrangement = Arrangement.spacedBy(dimensionResource(R.dimen.column_spacing)),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                imageVector = Icons.Filled.MailOutline,
                                contentDescription = "Mail icon",
                                tint = MaterialTheme.colorScheme.onPrimary
                            )
                            Text(
                                text = "Say hi!",
                                textAlign = TextAlign.Center,
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
fun PreviewAboutScreen() {
    CantoneseDictionaryTheme {
        AboutScreen(navController = rememberNavController())
    }
}